use reqwest::Client;
use serde::{Deserialize, Serialize};
use tauri::{AppHandle, Emitter};
use futures_util::StreamExt;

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

    let mut stream = res.bytes_stream();
    
    while let Some(chunk) = stream.next().await {
        match chunk {
            Ok(bytes) => {
                if let Ok(text) = String::from_utf8(bytes.to_vec()) {
                    let _ = app.emit(event_id, text);
                }
            }
            Err(e) => {
                let _ = app.emit(event_id, format!("[ERROR: {}]", e));
                break;
            }
        }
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

pub async fn index_directory(client: &Client, req: IndexRequest) -> Result<serde_json::Value, String> {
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
