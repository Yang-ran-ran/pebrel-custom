#!/usr/bin/env python3
"""Strict, idempotent patch for the official Pebrel 2.6.x source."""
from pathlib import Path
import re

ROOT = Path.cwd()


def edit(path, old, new, count=1):
    file = ROOT / path
    text = file.read_text(encoding="utf-8")
    if new in text:
        return
    found = text.count(old)
    if found != count:
        raise SystemExit(f"{path}: expected {count} occurrence(s), found {found}")
    file.write_text(text.replace(old, new), encoding="utf-8")


# CLI command and dispatch.
edit("pebrel_app/src/cli.rs",
     "    Agent(AgentOptions),\n",
     "    Agent(AgentOptions),\n    /// Start an interactive chat using this Agent's configured API provider.\n    Chat(ChatOptions),\n")
edit("pebrel_app/src/cli.rs",
     "#[derive(Args, Debug)]\npub struct AgentOptions {\n    #[clap(subcommand)]\n    pub command: AgentCommand,\n}\n",
     "#[derive(Args, Debug)]\npub struct AgentOptions {\n    #[clap(subcommand)]\n    pub command: AgentCommand,\n}\n\n/// Interactive API chat for an Agent whose native CLI is unavailable.\n#[derive(Args, Debug)]\npub struct ChatOptions {\n    /// Agent name or shortcut (for example: deepseek, chatgpt, claude).\n    pub agent: String,\n    /// Optional first message; remaining messages are entered interactively.\n    #[clap(num_args = 0..)]\n    pub prompt: Vec<String>,\n}\n")
edit("pebrel_app/src/main.rs", "mod ai_assistant;\n", "mod ai_assistant;\nmod ai_chat;\n")
edit("pebrel_app/src/main.rs",
     "        Some(Subcommands::Agent(options)) => runtime_api::shortcuts::agent(options)?,\n",
     "        Some(Subcommands::Agent(options)) => runtime_api::shortcuts::agent(options)?,\n        Some(Subcommands::Chat(options)) => std::process::exit(ai_chat::run(options)),\n")

# Associate DeepSeek/Qwen/Kimi presets with their corresponding Agent identity.
edit("pebrel_app/src/ai_providers.rs",
     "        AgentKind::parse(&self.agent).unwrap_or(match self.kind {\n            ProviderKind::Anthropic => AgentKind::Claude,\n            ProviderKind::Google => AgentKind::Gemini,\n            _ => AgentKind::Codex,\n        })",
     "        AgentKind::parse(&self.agent).unwrap_or(match self.kind {\n            ProviderKind::Anthropic => AgentKind::Claude,\n            ProviderKind::Google => AgentKind::Gemini,\n            ProviderKind::DeepSeek => AgentKind::Dsh,\n            ProviderKind::Qwen => AgentKind::Qwen,\n            ProviderKind::Kimi => AgentKind::Kimi,\n            _ => AgentKind::Codex,\n        })")
edit("pebrel_app/src/ai_providers.rs",
     "    /// CLI 的已应用状态独立于内置助手选中项，也独立于其他 CLI。",
     "    /// Per-Agent selected provider: native CLI config where supported, and API fallback elsewhere.")

# A selected provider for Agents without a native config exporter means API route.
edit("pebrel_app/src/gpui_shell/settings_pane/providers.rs",
"""        if !matches!(provider.agent_kind(), AgentKind::Claude | AgentKind::Codex) {
            self.provider_status =
                Some(ProviderStatus::Notice(crate::i18n::Message::ProvidersCliUnsupported));
            cx.notify();
            return;
        }""",
"""        if !matches!(provider.agent_kind(), AgentKind::Claude | AgentKind::Codex) {
            let mut next = self.provider_store.clone();
            next.cli_active.insert(provider.agent_kind().slug().to_owned(), provider.id.clone());
            next.active_id = provider.id;
            match crate::ai_providers::save(&next) {
                Ok(()) => {
                    self.provider_store = next;
                    self.provider_status = Some(ProviderStatus::Saved);
                },
                Err(error) => self.provider_status = Some(ProviderStatus::Error(error.to_string())),
            }
            cx.notify();
            return;
        }""")
edit("pebrel_app/src/gpui_shell/settings_pane/providers.rs",
"""            let applied = if store.cli_active.get(provider.agent_kind().slug()) == Some(&id) {
                if provider.agent_kind() == AgentKind::Claude {
                    crate::ai_providers::apply_claude_provider(provider).map(|_| ())
                } else {
                    crate::codex_config::apply_provider(provider).map(|_| ())
                }
            } else {
                Ok(())
            };""",
"""            let applied = if store.cli_active.get(provider.agent_kind().slug()) == Some(&id) {
                match provider.agent_kind() {
                    AgentKind::Claude => crate::ai_providers::apply_claude_provider(provider).map(|_| ()),
                    AgentKind::Codex => crate::codex_config::apply_provider(provider).map(|_| ()),
                    _ => Ok(()),
                }
            } else {
                Ok(())
            };""")
edit("pebrel_app/src/gpui_shell/settings_pane/providers.rs",
"""        let kind = match self.provider_ui.agent {
            AgentKind::Claude => ProviderKind::Anthropic,
            AgentKind::Gemini => ProviderKind::Google,
            _ => ProviderKind::Custom,
        };""",
"""        let kind = match self.provider_ui.agent {
            AgentKind::Claude => ProviderKind::Anthropic,
            AgentKind::Gemini => ProviderKind::Google,
            AgentKind::Codex => ProviderKind::OpenAi,
            AgentKind::Dsh => ProviderKind::DeepSeek,
            AgentKind::Qwen => ProviderKind::Qwen,
            AgentKind::Kimi => ProviderKind::Kimi,
            _ => ProviderKind::Custom,
        };""")

# All first-class Agent identities get a provider page.
view_path = ROOT / "pebrel_app/src/gpui_shell/settings_pane/providers/view.rs"
view_text = view_path.read_text(encoding="utf-8")
agent_pattern = r"for kind in \[\s*AgentKind::Claude,\s*AgentKind::Codex,\s*AgentKind::Gemini,\s*AgentKind::OpenCode,\s*AgentKind::Grok,\s*AgentKind::Pi,\s*AgentKind::Hermes,\s*AgentKind::Kimi,\s*\] \{"
if "for kind in AgentKind::ALL {" not in view_text:
    view_text, replaced = re.subn(agent_pattern, "for kind in AgentKind::ALL {", view_text)
    if replaced != 2:
        raise SystemExit(f"providers/view.rs: expected two Agent selector lists, replaced {replaced}")
    view_path.write_text(view_text, encoding="utf-8")
edit("pebrel_app/src/gpui_shell/settings_pane/providers/view.rs",
     ".label(language.text(Message::ProvidersSwitch))",
     """.label(if matches!(provider.agent_kind(), AgentKind::Claude | AgentKind::Codex) {
                                        language.text(Message::ProvidersSwitch)
                                    } else {
                                        "Use API"
                                    })""")

# Add an API setup button beside every Hook row, opening the matching provider page.
edit("pebrel_app/src/gpui_shell/settings_pane/agents.rs",
""".child(text)
            .child(
                div()
                    .id(("agent-hook-status", index))""",
""".child(text)
            .child(
                Button::new(SharedString::from(format!("agent-api-{}", agent.slug())))
                    .ghost()
                    .small()
                    .label("API")
                    .tooltip("Open this Agent's API provider editor")
                    .on_click(cx.listener(move |this, _, window, cx| {
                        cx.stop_propagation();
                        this.provider_ui.agent = agent;
                        this.active_section = 3;
                        this.provider_status = None;
                        let provider_id = this.provider_store
                            .cli_active
                            .get(agent.slug())
                            .cloned()
                            .or_else(|| this.provider_store.providers.iter()
                                .find(|provider| provider.agent_kind() == agent)
                                .map(|provider| provider.id.clone()));
                        if let Some(id) = provider_id {
                            this.select_provider(id, window, cx);
                        } else {
                            this.add_provider(window, cx);
                        }
                        cx.notify();
                    })),
            )
            .child(
                div()
                    .id(("agent-hook-status", index))""")

chat_source = r'''//! Interactive API fallback for Agent commands whose native CLI is absent.
use std::io::{self, BufRead, Write};
use std::time::Duration;

use serde_json::{json, Value};
use zeroize::Zeroizing;

use crate::ai_agents::AgentKind;
use crate::ai_providers::{self, AiProvider, ProviderKind, ProviderStore};
use crate::cli::ChatOptions;

const SYSTEM_PROMPT: &str = "You are a helpful assistant. Answer clearly and accurately.";

pub fn run(options: ChatOptions) -> i32 {
    let Some(agent) = parse_agent(&options.agent) else {
        eprintln!("Unknown Agent: {}.", options.agent);
        return 2;
    };
    let store = ai_providers::load();
    let Some((provider, key)) = resolve_provider(&store, agent) else {
        print_setup_card(agent, &store);
        return 2;
    };

    println!("╭─ Pebrel API Chat ─────────────────────────────────────────╮");
    println!("│ Agent: {:<51}│", agent.display_name());
    println!("│ Provider: {:<49}│", provider.name);
    println!("│ Model: {:<51}│", provider.model);
    println!("╰───────────────────────────────────────────────────────────╯");
    println!("Type /help, /clear or /exit.\\n");

    let stdin = io::stdin();
    let mut messages: Vec<(String, String)> = Vec::new();
    let first = options.prompt.join(" ").trim().to_owned();
    if !first.is_empty() && !send_turn(&provider, &key, &mut messages, &first) {
        return 1;
    }

    loop {
        print!("You > ");
        if io::stdout().flush().is_err() {
            return 1;
        }
        let mut line = String::new();
        match stdin.lock().read_line(&mut line) {
            Ok(0) => break,
            Ok(_) => {},
            Err(error) => {
                eprintln!("Input failed: {error}");
                return 1;
            }
        }
        let prompt = line.trim();
        if prompt.is_empty() { continue; }
        match prompt {
            "/exit" | "/quit" => break,
            "/clear" => { messages.clear(); println!("Context cleared.\\n"); continue; },
            "/help" => { println!("/clear  Clear context\\n/exit   Exit API chat\\n"); continue; },
            _ => {},
        }
        let _ = send_turn(&provider, &key, &mut messages, prompt);
    }
    0
}

fn parse_agent(raw: &str) -> Option<AgentKind> {
    match raw.trim().to_ascii_lowercase().as_str() {
        "deepseek" | "deepseek-harness" => Some(AgentKind::Dsh),
        "chatgpt" | "openai" => Some(AgentKind::Codex),
        other => AgentKind::parse(other),
    }
}

fn resolve_provider(store: &ProviderStore, agent: AgentKind) -> Option<(AiProvider, Zeroizing<String>)> {
    let preferred = store.cli_active.get(agent.slug()).and_then(|id| {
        store.providers.iter().find(|provider| provider.id == *id && provider.enabled)
    });
    let provider = preferred.or_else(|| {
        store.providers.iter().find(|provider| provider.enabled && provider.agent_kind() == agent)
    })?.clone();
    let key = if provider.kind.requires_api_key() {
        let bytes = ai_providers::load_api_key(&provider.id).ok()??;
        Zeroizing::new(String::from_utf8(bytes).ok()?)
    } else {
        Zeroizing::new(String::new())
    };
    Some((provider, key))
}

fn print_setup_card(agent: AgentKind, store: &ProviderStore) {
    println!();
    println!("╭─ API provider not configured ──────────────────────────────╮");
    println!("│ Agent: {:<51}│", agent.display_name());
    println!("│ No usable API provider or credential was found.           │");
    println!("│                                                            │");
    println!("│ 1. Open Pebrel Settings → Agents.                          │");
    println!("│ 2. Click the API button on this Agent's row.                │");
    println!("│ 3. Add a provider, model and API key, then save.             │");
    if store.cli_active.contains_key(agent.slug()) {
        println!("│ The selected provider is missing or its credential failed.│");
    }
    println!("│ API keys are stored in the OS credential manager.           │");
    println!("╰───────────────────────────────────────────────────────────╯");
    println!();
}

fn send_turn(provider: &AiProvider, key: &Zeroizing<String>, history: &mut Vec<(String, String)>, prompt: &str) -> bool {
    history.push(("user".into(), prompt.to_owned()));
    match request(provider, key, history) {
        Ok(answer) if !answer.trim().is_empty() => {
            println!("\\n{} > {}\\n", provider.name, answer.trim());
            history.push(("assistant".into(), answer));
            true
        },
        Ok(_) => { history.pop(); eprintln!("The provider returned an empty response."); false },
        Err(error) => { history.pop(); eprintln!("API request failed: {error}"); false },
    }
}

fn request(provider: &AiProvider, key: &Zeroizing<String>, history: &[(String, String)]) -> Result<String, String> {
    let base = provider.base_url.trim().trim_end_matches('/');
    if !(base.starts_with("https://") || base.starts_with("http://")) {
        return Err("The provider endpoint must start with http:// or https://".into());
    }
    let (url, body) = match provider.kind {
        ProviderKind::Anthropic => {
            let url = if provider.full_url { base.to_owned() } else { format!("{base}/messages") };
            let messages: Vec<Value> = history.iter().map(|(role, content)| json!({"role": role, "content": content})).collect();
            (url, json!({"model": provider.model, "system": SYSTEM_PROMPT, "max_tokens": 4096, "messages": messages}))
        },
        ProviderKind::Google => {
            let model = provider.model.trim().trim_start_matches("models/");
            let url = if provider.full_url { base.to_owned() } else { format!("{base}/models/{model}:generateContent") };
            let contents: Vec<Value> = history.iter().map(|(role, content)| json!({
                "role": if role == "assistant" { "model" } else { "user" },
                "parts": [{"text": content}],
            })).collect();
            (url, json!({"systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]}, "contents": contents, "generationConfig": {"maxOutputTokens": 4096}}))
        },
        ProviderKind::AzureOpenAi => {
            let url = if provider.full_url { base.to_owned() } else { format!("{base}/{}/chat/completions?api-version=2024-10-21", provider.model) };
            (url, openai_body(provider, history))
        },
        _ => {
            let url = if provider.full_url { base.to_owned() } else { format!("{base}/chat/completions") };
            (url, openai_body(provider, history))
        },
    };

    let client: ureq::Agent = ureq::config::Config::builder()
        .timeout_global(Some(Duration::from_secs(180)))
        .http_status_as_error(false)
        .build()
        .new_agent();
    let mut req = client.post(&url);
    req = match provider.kind {
        ProviderKind::Anthropic => req.header("x-api-key", key.as_str()).header("anthropic-version", "2023-06-01"),
        ProviderKind::Google => req.header("x-goog-api-key", key.as_str()),
        ProviderKind::AzureOpenAi => req.header("api-key", key.as_str()),
        _ if key.is_empty() => req,
        _ => {
            let bearer = Zeroizing::new(format!("Bearer {}", key.as_str()));
            req.header("Authorization", bearer.as_str())
        },
    };
    let mut response = req.send_json(&body).map_err(|error| error.to_string())?;
    let status = response.status().as_u16();
    let value: Value = response.body_mut().read_json().map_err(|error| error.to_string())?;
    if !(200..300).contains(&status) {
        let message = value["error"]["message"].as_str().or_else(|| value["message"].as_str()).unwrap_or("provider returned an HTTP error");
        return Err(format!("HTTP {status}: {message}"));
    }
    match provider.kind {
        ProviderKind::Anthropic => value["content"].as_array()
            .and_then(|items| items.iter().find_map(|item| item["text"].as_str()))
            .map(str::to_owned).ok_or_else(|| "Anthropic response did not contain text".into()),
        ProviderKind::Google => value["candidates"][0]["content"]["parts"][0]["text"]
            .as_str().map(str::to_owned).ok_or_else(|| "Google response did not contain text".into()),
        _ => {
            if let Some(content) = value["choices"][0]["message"]["content"].as_str() {
                Ok(content.to_owned())
            } else if let Some(parts) = value["choices"][0]["message"]["content"].as_array() {
                Ok(parts.iter().filter_map(|part| part["text"].as_str()).collect::<Vec<_>>().join("\\n"))
            } else {
                Err("OpenAI-compatible response did not contain message text".into())
            }
        },
    }
}

fn openai_body(provider: &AiProvider, history: &[(String, String)]) -> Value {
    let mut messages = vec![json!({"role": "system", "content": SYSTEM_PROMPT})];
    messages.extend(history.iter().map(|(role, content)| json!({"role": role, "content": content})));
    json!({"model": provider.model, "messages": messages})
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn shortcuts_resolve_agent_names() {
        assert_eq!(parse_agent("deepseek"), Some(AgentKind::Dsh));
        assert_eq!(parse_agent("deepseek-harness"), Some(AgentKind::Dsh));
        assert_eq!(parse_agent("chatgpt"), Some(AgentKind::Codex));
        assert_eq!(parse_agent("claude"), Some(AgentKind::Claude));
        assert_eq!(parse_agent("not-an-agent"), None);
    }

    #[test]
    fn presets_resolve_to_their_agent() {
        assert_eq!(AiProvider::preset(ProviderKind::DeepSeek, "d").agent_kind(), AgentKind::Dsh);
        assert_eq!(AiProvider::preset(ProviderKind::Qwen, "q").agent_kind(), AgentKind::Qwen);
        assert_eq!(AiProvider::preset(ProviderKind::Kimi, "k").agent_kind(), AgentKind::Kimi);
    }
}
'''
chat_path = ROOT / "pebrel_app/src/ai_chat.rs"
if not chat_path.exists():
    chat_path.write_text(chat_source, encoding="utf-8")

# Add a shell function for every known Agent. It checks for the native executable
# on every invocation, preserving local-first behavior even after PATH changes.
names = {
    "claude": ("claude", "claude"), "codex": ("codex", "chatgpt"),
    "gemini": ("gemini", "gemini"), "aider": ("aider", "aider"),
    "amp": ("amp", "amp"), "opencode": ("opencode", "opencode"),
    "copilot": ("copilot", "copilot"), "cursor-agent": ("cursor-agent", "cursor"),
    "goose": ("goose", "goose"), "droid": ("droid", "droid"),
    "pi": ("pi", "pi"), "auggie": ("auggie", "auggie"),
    "hermes": ("hermes", "hermes"), "vibe": ("vibe", "vibe"),
    "agy": ("agy", "antigravity"), "grok": ("grok", "grok"),
    "qwen": ("qwen", "qwen"), "omp": ("omp", "omp"),
    "cline": ("cline", "cline"), "devin": ("devin", "devin"),
    "kimi": ("kimi", "kimi"), "kiro": ("kiro", "kiro"),
    "kilo": ("kilo", "kilo"), "qoder": ("qodercli", "qoder"),
    "maki": ("maki", "maki"), "trae": ("trae-cli", "trae"),
    "codebuddy": ("codebuddy", "codebuddy"),
    "command-code": ("command-code", "command-code"),
}
bash = r'''
# Local-first Agent commands: launch the native CLI when installed, otherwise API chat.
_pebrel_agent_fallback() {
    local executable="$1" agent="$2"
    shift 2
    if type -P "$executable" >/dev/null 2>&1; then
        command "$executable" "$@"
    else
        command pebrel chat "$agent" "$@"
    fi
}
'''
for name, (executable, agent) in names.items():
    bash += f'''
if ! declare -F {name} >/dev/null 2>&1 && ! alias {name} >/dev/null 2>&1; then
    {name}() {{ _pebrel_agent_fallback {executable} {agent} "$@"; }}
fi
'''
bash += r'''
if ! declare -F deepseek >/dev/null 2>&1 && ! alias deepseek >/dev/null 2>&1; then
    deepseek() {
        if type -P deepseek >/dev/null 2>&1; then command deepseek "$@"
        elif type -P dsh >/dev/null 2>&1; then command dsh --profile tui "$@"
        else command pebrel chat deepseek "$@"; fi
    }
fi
if ! declare -F dsh >/dev/null 2>&1 && ! alias dsh >/dev/null 2>&1; then
    dsh() {
        if type -P dsh >/dev/null 2>&1; then command dsh --profile tui "$@"
        else command pebrel chat deepseek "$@"; fi
    }
fi
if ! declare -F chatgpt >/dev/null 2>&1 && ! alias chatgpt >/dev/null 2>&1; then
    chatgpt() {
        if type -P chatgpt >/dev/null 2>&1; then command chatgpt "$@"
        elif type -P codex >/dev/null 2>&1; then command codex "$@"
        else command pebrel chat chatgpt "$@"; fi
    }
fi
'''
bash_path = ROOT / "pebrel_app/res/shell/bashrc"
bash_text = bash_path.read_text(encoding="utf-8")
if "_pebrel_agent_fallback()" not in bash_text:
    bash_path.write_text(bash_text.rstrip() + "\n\n" + bash.strip() + "\n", encoding="utf-8")

powershell = r'''
# Local-first Agent commands: native applications win; API chat is the fallback.
function global:Invoke-PebrelAgentFallback {
    param([string]$LocalCommand, [string]$Agent, [string[]]$AgentArgs = @())
    $resolved = Get-Command -Name $LocalCommand -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($resolved) { & $resolved.Source @AgentArgs } else { & pebrel chat $Agent @AgentArgs }
}
function global:Invoke-PebrelDeepSeekFallback {
    param([string[]]$AgentArgs = @())
    $native = Get-Command -Name deepseek -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($native) { & $native.Source @AgentArgs; return }
    $dsh = Get-Command -Name dsh -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($dsh) { & $dsh.Source --profile tui @AgentArgs; return }
    & pebrel chat deepseek @AgentArgs
}
function global:Invoke-PebrelChatGptFallback {
    param([string[]]$AgentArgs = @())
    $native = Get-Command -Name chatgpt -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($native) { & $native.Source @AgentArgs; return }
    $codex = Get-Command -Name codex -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($codex) { & $codex.Source @AgentArgs; return }
    & pebrel chat chatgpt @AgentArgs
}
'''
for name, (executable, agent) in names.items():
    powershell += f'''
if (-not (Get-Command -Name {name} -CommandType Function,Alias -ErrorAction SilentlyContinue)) {{
    function global:{name} {{ param([Parameter(ValueFromRemainingArguments=$true)][string[]]$AgentArgs); Invoke-PebrelAgentFallback -LocalCommand '{executable}' -Agent '{agent}' -AgentArgs $AgentArgs }}
}}
'''
powershell += r'''
if (-not (Get-Command -Name deepseek -CommandType Function,Alias -ErrorAction SilentlyContinue)) {
    function global:deepseek { param([Parameter(ValueFromRemainingArguments=$true)][string[]]$AgentArgs); Invoke-PebrelDeepSeekFallback -AgentArgs $AgentArgs }
}
if (-not (Get-Command -Name dsh -CommandType Function,Alias -ErrorAction SilentlyContinue)) {
    function global:dsh { param([Parameter(ValueFromRemainingArguments=$true)][string[]]$AgentArgs); Invoke-PebrelDeepSeekFallback -AgentArgs $AgentArgs }
}
if (-not (Get-Command -Name chatgpt -CommandType Function,Alias -ErrorAction SilentlyContinue)) {
    function global:chatgpt { param([Parameter(ValueFromRemainingArguments=$true)][string[]]$AgentArgs); Invoke-PebrelChatGptFallback -AgentArgs $AgentArgs }
}
'''
ps_path = ROOT / "pebrel_app/res/shell/powershell.ps1"
ps_text = ps_path.read_text(encoding="utf-8")
if "Invoke-PebrelAgentFallback" not in ps_text:
    ps_path.write_text(ps_text.rstrip() + "\n\n" + powershell.strip() + "\n", encoding="utf-8")

print("Pebrel Agent API chat patch applied.")
