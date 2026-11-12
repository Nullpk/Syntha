use futures_util::StreamExt;
use reqwest::Client;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};

#[derive(Serialize, Deserialize, Clone)]
pub struct ChatMessage {
    pub role: String,
    pub content: String,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct ChatRequest {
    pub model: String,
    pub messages: Vec<ChatMessage>,
    pub temperature: f32,
    pub stream: bool,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct ChatResponse {
    pub content: String,
    pub model: String,
}

const AI_CORE_URL: &str = "http://127.0.0.1:8000";

pub fn get_session_token() -> Option<String> {
    if let Ok(tok) = std::env::var("NEXUS_SESSION_TOKEN") {
        if !tok.trim().is_empty() {
            return Some(tok.trim().to_string());
        }
    }
    let possible_paths = [
        "../../../services/ai-core/.nexus_session_secret",
        "../../services/ai-core/.nexus_session_secret",
        "../services/ai-core/.nexus_session_secret",
        "services/ai-core/.nexus_session_secret",
        ".nexus_session_secret",
    ];
    for p in &possible_paths {
        if let Ok(content) = std::fs::read_to_string(p) {
            let trimmed = content.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
    }

    if let Ok(appdata) = std::env::var("APPDATA") {
        let p = std::path::Path::new(&appdata).join("NexusAI").join(".nexus_session_secret");
        if let Ok(content) = std::fs::read_to_string(p) {
            let trimmed = content.trim();
            if !trimmed.is_empty() {
                return Some(trimmed.to_string());
            }
        }
    }

    if let Ok(mut current) = std::env::current_dir() {
        for _ in 0..6 {
            let candidate1 = current.join("services").join("ai-core").join(".nexus_session_secret");
            if let Ok(content) = std::fs::read_to_string(&candidate1) {
                let trimmed = content.trim();
                if !trimmed.is_empty() {
                    return Some(trimmed.to_string());
                }
            }
            let candidate2 = current.join(".nexus_session_secret");
            if let Ok(content) = std::fs::read_to_string(&candidate2) {
                let trimmed = content.trim();
                if !trimmed.is_empty() {
                    return Some(trimmed.to_string());
                }
            }
            if !current.pop() {
                break;
            }
        }
    }

    None
}

pub async fn list_models(client: &Client) -> Result<Vec<serde_json::Value>, String> {
    let res = client
        .get(format!("{}/models", AI_CORE_URL))
        .send()
        .await
        .map_err(|e| e.to_string())?;

    let data: serde_json::Value = res.json().await.map_err(|e| e.to_string())?;
    let models = data["models"].as_array().cloned().unwrap_or_default();
    Ok(models)
}

pub async fn chat_stream(
    app: AppHandle,
    client: &Client,
    request: ChatRequest,
    provider_id: &str,
    event_id: &str,
) -> Result<(), String> {
    let mut req = request.clone();
    req.stream = true;

    let res = client
        .post(format!("{}/chat?provider_id={}", AI_CORE_URL, provider_id))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    if !res.status().is_success() {
        let status = res.status();
        let body = res.text().await.unwrap_or_default();
        return Err(format!("AI Core HTTP {}: {}", status, body));
    }

    let mut stream = res.bytes_stream();
    let mut utf8_buf: Vec<u8> = Vec::new();

    while let Some(chunk) = stream.next().await {
        match chunk {
            Ok(bytes) => {
                utf8_buf.extend_from_slice(&bytes);
                match std::str::from_utf8(&utf8_buf) {
                    Ok(valid) => {
                        if !valid.is_empty() {
                            let _ = app.emit(event_id, valid.to_string());
                        }
                        utf8_buf.clear();
                    }
                    Err(err) => {
                        let valid_up_to = err.valid_up_to();
                        if valid_up_to > 0 {
                            if let Ok(valid) = std::str::from_utf8(&utf8_buf[..valid_up_to]) {
                                let _ = app.emit(event_id, valid.to_string());
                            }
                            utf8_buf.drain(..valid_up_to);
                        }
                        if err.error_len().is_some() {
                            // Invalid UTF-8 byte sequence: emit lossily and clear
                            let lossy = String::from_utf8_lossy(&utf8_buf).to_string();
                            let _ = app.emit(event_id, lossy);
                            utf8_buf.clear();
                        }
                    }
                }
            }
            Err(e) => {
                let _ = app.emit(event_id, format!("[ERROR: {}]", e));
                break;
            }
        }
    }

    if !utf8_buf.is_empty() {
        let _ = app.emit(event_id, String::from_utf8_lossy(&utf8_buf).to_string());
    }

    let _ = app.emit(event_id, "[DONE]");

    Ok(())
}

#[derive(Serialize, Deserialize, Clone)]
pub struct IndexRequest {
    pub directory_path: String,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct SearchRequest {
    pub query: String,
    pub limit: u32,
}

pub async fn index_directory(
    client: &Client,
    req: IndexRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/rag/index", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn search_rag(client: &Client, req: SearchRequest) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/rag/search", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

#[derive(Serialize, Deserialize, Clone)]
pub struct MCPConnectRequest {
    pub server_id: String,
    pub command: String,
    pub args: Vec<String>,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct MCPExecuteRequest {
    pub server_id: String,
    pub tool_name: String,
    pub arguments: serde_json::Value,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct MCPDisconnectRequest {
    pub server_id: String,
}

pub async fn mcp_servers(client: &Client) -> Result<serde_json::Value, String> {
    let res = client
        .get(format!("{}/mcp/servers", AI_CORE_URL))
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn mcp_connect(
    client: &Client,
    req: MCPConnectRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/mcp/connect", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn mcp_disconnect(
    client: &Client,
    req: MCPDisconnectRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/mcp/disconnect", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn mcp_tools(client: &Client) -> Result<serde_json::Value, String> {
    let res = client
        .get(format!("{}/mcp/tools", AI_CORE_URL))
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn mcp_execute(
    client: &Client,
    req: MCPExecuteRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/mcp/execute", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

#[derive(Serialize, Deserialize, Clone)]
pub struct MemoryFactRequest {
    pub fact: String,
    pub context: Option<String>,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct AgentChatRequest {
    pub user_message: String,
    pub session_history: Option<Vec<std::collections::HashMap<String, String>>>,
    pub provider_id: String,
    pub teacher_id: Option<String>,
    pub training_mode: Option<bool>,
}


pub async fn add_memory(
    client: &Client,
    req: MemoryFactRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/agent/memory", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn get_memory(
    client: &Client,
    query: Option<String>,
) -> Result<serde_json::Value, String> {
    let mut url = format!("{}/agent/memory", AI_CORE_URL);
    if let Some(q) = query {
        let encoded: String = q
            .bytes()
            .map(|b| match b {
                b'A'..=b'Z' | b'a'..=b'z' | b'0'..=b'9' | b'-' | b'_' | b'.' | b'~' => {
                    (b as char).to_string()
                }
                b' ' => "+".to_string(),
                _ => format!("%{:02X}", b),
            })
            .collect();
        url = format!("{}?query={}", url, encoded);
    }

    let res = client.get(url).send().await.map_err(|e| e.to_string())?;
    if !res.status().is_success() {
        let status = res.status();
        let body = res.text().await.unwrap_or_default();
        return Err(format!("AI Core HTTP {}: {}", status, body));
    }

    res.json().await.map_err(|e| e.to_string())
}

pub async fn agent_chat(
    client: &Client,
    req: AgentChatRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/agent/chat", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    let text = res.text().await.map_err(|e| e.to_string())?;
    match serde_json::from_str::<serde_json::Value>(&text) {
        Ok(val) => Ok(val),
        Err(_) => Ok(serde_json::json!({
            "content": text,
            "model": "error"
        }))
    }
}

#[derive(Serialize, Deserialize, Clone)]
pub struct PlanRequest {
    pub objective: String,
    pub provider_id: String,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct BrowserRequest {
    pub action: String,
    pub url: Option<String>,
    pub selector: Option<String>,
}

#[derive(Serialize, Deserialize, Clone)]
pub struct ComputerRequest {
    pub action: String,
    pub command: Option<String>,
    pub filepath: Option<String>,
}

pub async fn generate_plan(client: &Client, req: PlanRequest) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/agent/plan", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn browser_action(
    client: &Client,
    req: BrowserRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/automation/browser", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

pub async fn computer_action(
    client: &Client,
    req: ComputerRequest,
) -> Result<serde_json::Value, String> {
    let res = client
        .post(format!("{}/automation/computer", AI_CORE_URL))
        .json(&req)
        .send()
        .await
        .map_err(|e| e.to_string())?;

    res.json().await.map_err(|e| e.to_string())
}

