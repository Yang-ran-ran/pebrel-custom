//! Direct API chat contracts shared by built-in cloud agents.
//!
//! This module deliberately does not launch a provider CLI. It prepares the
//! OpenAI-compatible chat-completions contract so API-backed agents can work
//! even when their local CLI is not installed.

use serde::{Deserialize, Serialize};

use crate::ai_providers::{AiProvider, ProviderKind};

#[derive(Debug, Clone, Copy, PartialEq, Eq, Serialize, Deserialize)]
#[serde(rename_all = "lowercase")]
pub(crate) enum ChatRole {
    System,
    User,
    Assistant,
}

#[derive(Debug, Clone, PartialEq, Eq, Serialize, Deserialize)]
pub(crate) struct ChatMessage {
    pub role: ChatRole,
    pub content: String,
}

impl ChatMessage {
    pub(crate) fn new(role: ChatRole, content: impl Into<String>) -> Self {
        Self { role, content: content.into() }
    }
}

#[derive(Debug, Clone, Serialize)]
pub(crate) struct ChatCompletionRequest<'a> {
    pub model: &'a str,
    pub messages: &'a [ChatMessage],
    pub stream: bool,
}

#[derive(Debug, Deserialize)]
pub(crate) struct ChatCompletionResponse {
    pub choices: Vec<ChatCompletionChoice>,
}

#[derive(Debug, Deserialize)]
pub(crate) struct ChatCompletionChoice {
    pub message: ChatCompletionMessage,
}

#[derive(Debug, Deserialize)]
pub(crate) struct ChatCompletionMessage {
    pub content: String,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub(crate) enum ApiChatConfigError {
    UnsupportedProtocol,
    MissingModel,
    InvalidEndpoint,
}

/// Resolve the OpenAI-compatible chat-completions endpoint for a provider.
/// Providers marked as full URLs are treated as an explicit endpoint override.
pub(crate) fn chat_completions_url(
    provider: &AiProvider,
) -> Result<String, ApiChatConfigError> {
    if !provider.kind.uses_openai_protocol() {
        return Err(ApiChatConfigError::UnsupportedProtocol);
    }
    if provider.model.trim().is_empty() {
        return Err(ApiChatConfigError::MissingModel);
    }

    let base = provider.base_url.trim().trim_end_matches('/');
    if !(base.starts_with("https://") || base.starts_with("http://")) {
        return Err(ApiChatConfigError::InvalidEndpoint);
    }
    let endpoint = if provider.full_url {
        base.to_owned()
    } else {
        if provider.kind == ProviderKind::AzureOpenAi {
            return Err(ApiChatConfigError::InvalidEndpoint);
        }
        format!("{base}/chat/completions")
    };

    endpoint
        .parse::<ureq::http::Uri>()
        .map_err(|_| ApiChatConfigError::InvalidEndpoint)?;
    Ok(endpoint)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn resolves_openai_and_deepseek_chat_endpoints() {
        let openai = AiProvider::preset(ProviderKind::OpenAi, "openai");
        assert_eq!(
            chat_completions_url(&openai).as_deref(),
            Ok("https://api.openai.com/v1/chat/completions")
        );

        let deepseek = AiProvider::preset(ProviderKind::DeepSeek, "deepseek");
        assert_eq!(
            chat_completions_url(&deepseek).as_deref(),
            Ok("https://api.deepseek.com/v1/chat/completions")
        );
    }

    #[test]
    fn supports_explicit_custom_endpoint_override() {
        let mut custom = AiProvider::preset(ProviderKind::Custom, "custom");
        custom.model = "my-model".into();
        custom.base_url = "https://gateway.example/v1/chat/completions".into();
        custom.full_url = true;
        assert_eq!(
            chat_completions_url(&custom).as_deref(),
            Ok("https://gateway.example/v1/chat/completions")
        );
    }

    #[test]
    fn rejects_missing_model_invalid_endpoint_and_non_openai_protocol() {
        let mut provider = AiProvider::preset(ProviderKind::DeepSeek, "deepseek");
        provider.model.clear();
        assert_eq!(chat_completions_url(&provider), Err(ApiChatConfigError::MissingModel));

        provider.model = "deepseek-flash".into();
        provider.base_url = "not-a-url".into();
        assert_eq!(chat_completions_url(&provider), Err(ApiChatConfigError::InvalidEndpoint));

        let anthropic = AiProvider::preset(ProviderKind::Anthropic, "anthropic");
        assert_eq!(
            chat_completions_url(&anthropic),
            Err(ApiChatConfigError::UnsupportedProtocol)
        );
    }
}
