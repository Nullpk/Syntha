use tauri::{Emitter, Manager};

pub mod ai;
pub mod db;
pub mod vision;

#[tauri::command]
async fn get_conversations(
    pool: tauri::State<'_, sqlx::SqlitePool>,
) -> Result<Vec<String>, String> {
    let rows = sqlx::query_scalar::<_, String>(
        "SELECT title FROM conversations ORDER BY updated_at DESC"
    )
    .fetch_all(&*pool)
    .await
    .map_err(|e| format!("Database error fetching conversations: {}", e))?;

    Ok(rows)
}

#[tauri::command]
async fn send_chat_message(
    app: tauri::AppHandle,
    client: tauri::State<'_, reqwest::Client>,
    request: ai::ChatRequest,
    provider_id: String,
    event_id: String,
) -> Result<(), String> {
    let client = (*client).clone();
    let app_err = app.clone();
    let event_err = event_id.clone();
    tauri::async_runtime::spawn(async move {
        if let Err(e) = ai::chat_stream(app, &client, request, &provider_id, &event_id).await {
            let _ = app_err.emit(&event_err, format!("[ERROR: {}]", e));
            let _ = app_err.emit(&event_err, "[DONE]");
        }
    });
    Ok(())
}

#[tauri::command]
async fn list_models(
    client: tauri::State<'_, reqwest::Client>,
) -> Result<Vec<serde_json::Value>, String> {
    ai::list_models(&client).await
}

#[tauri::command]
async fn index_directory(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::IndexRequest,
) -> Result<serde_json::Value, String> {
    ai::index_directory(&client, request).await
}

#[tauri::command]
async fn search_rag(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::SearchRequest,
) -> Result<serde_json::Value, String> {
    ai::search_rag(&client, request).await
}

#[tauri::command]
async fn mcp_servers(client: tauri::State<'_, reqwest::Client>) -> Result<serde_json::Value, String> {
    ai::mcp_servers(&client).await
}

#[tauri::command]
async fn mcp_connect(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::MCPConnectRequest,
) -> Result<serde_json::Value, String> {
    ai::mcp_connect(&client, request).await
}

#[tauri::command]
async fn mcp_disconnect(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::MCPDisconnectRequest,
) -> Result<serde_json::Value, String> {
    ai::mcp_disconnect(&client, request).await
}

#[tauri::command]
async fn mcp_tools(client: tauri::State<'_, reqwest::Client>) -> Result<serde_json::Value, String> {
    ai::mcp_tools(&client).await
}

#[tauri::command]
async fn mcp_execute(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::MCPExecuteRequest,
) -> Result<serde_json::Value, String> {
    ai::mcp_execute(&client, request).await
}

#[tauri::command]
async fn add_memory(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::MemoryFactRequest,
) -> Result<serde_json::Value, String> {
    ai::add_memory(&client, request).await
}

#[tauri::command]
async fn get_memory(
    client: tauri::State<'_, reqwest::Client>,
    query: Option<String>,
) -> Result<serde_json::Value, String> {
    ai::get_memory(&client, query).await
}

#[tauri::command]
async fn agent_chat(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::AgentChatRequest,
) -> Result<serde_json::Value, String> {
    ai::agent_chat(&client, request).await
}

#[tauri::command]
async fn generate_plan(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::PlanRequest,
) -> Result<serde_json::Value, String> {
    ai::generate_plan(&client, request).await
}

#[tauri::command]
async fn browser_action(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::BrowserRequest,
) -> Result<serde_json::Value, String> {
    ai::browser_action(&client, request).await
}

#[tauri::command]
async fn computer_action(
    client: tauri::State<'_, reqwest::Client>,
    request: ai::ComputerRequest,
) -> Result<serde_json::Value, String> {
    ai::computer_action(&client, request).await
}

#[tauri::command]
fn toggle_vision(enabled: bool) {
    vision::VISION_ENABLED.store(enabled, std::sync::atomic::Ordering::SeqCst);
}

#[tauri::command]
fn get_auth_token() -> Option<String> {
    ai::get_session_token()
}


#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .plugin(tauri_plugin_notification::init())
        .plugin(tauri_plugin_global_shortcut::Builder::new().build())
        .plugin(tauri_plugin_shell::init())
        .runtime(tauri_runtime_wry::Wry::default())
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
            }
            
            // Register global shortcut
            use tauri_plugin_global_shortcut::GlobalShortcutExt;
            use std::str::FromStr;
            if let Ok(shortcut_key) = tauri_plugin_global_shortcut::Shortcut::from_str("Ctrl+Space") {
                let _ = app.global_shortcut().on_shortcut(shortcut_key, |app, _shortcut, event| {
                    if event.state() == tauri_plugin_global_shortcut::ShortcutState::Pressed {
                        if let Some(window) = app.get_webview_window("main") {
                            if window.is_visible().unwrap_or(false) {
                                let _ = window.hide();
                            } else {
                                let _ = window.show();
                                let _ = window.set_focus();
                            }
                        }
                    }
                });
            }

            // Create System Tray
            use tauri::tray::{TrayIconBuilder, TrayIconEvent};
            let _tray = TrayIconBuilder::new()
                .tooltip("Nexus AI OS")
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click { .. } = event {
                        if let Some(window) = tray.app_handle().get_webview_window("main") {
                            if window.is_visible().unwrap_or(false) {
                                let _ = window.hide();
                            } else {
                                let _ = window.show();
                                let _ = window.set_focus();
                            }
                        }
                    }
                })
                .build(app);

            // Spawn Python Sidecar (Release builds only; in dev mode run 'npm run backend:dev')
            #[cfg(not(debug_assertions))]
            {
                use std::sync::Mutex;
                use tauri_plugin_shell::process::CommandEvent;
                if let Ok(sidecar_cmd) = app.shell().sidecar("nexus-ai-core") {
                    if let Ok((mut rx, child)) = sidecar_cmd.spawn() {
                        app.manage(Mutex::new(Some(child)));
                        tauri::async_runtime::spawn(async move {
                            while let Some(event) = rx.recv().await {
                                match event {
                                    CommandEvent::Stdout(line) => {
                                        println!("AI Core: {}", String::from_utf8_lossy(&line));
                                    }
                                    CommandEvent::Stderr(line) => {
                                        eprintln!("AI Core Err: {}", String::from_utf8_lossy(&line));
                                    }
                                    _ => {}
                                }
                            }
                        });
                    }
                }
            }

            // Initialize Database
            let app_handle = app.handle();
            let app_dir = app_handle
                .path()
                .app_data_dir()
                .expect("Failed to get app data dir");
            if !app_dir.exists() {
                std::fs::create_dir_all(&app_dir).expect("Failed to create app data dir");
            }

            let pool = tauri::async_runtime::block_on(async {
                db::init_db(&app_dir)
                    .await
                    .expect("Failed to initialize database")
            });

            let mut default_headers = reqwest::header::HeaderMap::new();
            if let Some(token) = ai::get_session_token() {
                if let Ok(val) = reqwest::header::HeaderValue::from_str(&token) {
                    default_headers.insert("X-Nexus-Token", val);
                }
            }
            let client = reqwest::Client::builder()
                .default_headers(default_headers)
                .build()
                .unwrap_or_else(|_| reqwest::Client::new());
            let client_arc = std::sync::Arc::new(client.clone());
            
            // Start the background screen capture worker (Milestone 19)
            vision::start_vision_worker(app.handle().clone(), client_arc);

            app.manage(pool);
            app.manage(client);

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_conversations,
            send_chat_message,
            list_models,
            index_directory,
            search_rag,
            mcp_servers,
            mcp_connect,
            mcp_disconnect,
            mcp_tools,
            mcp_execute,
            add_memory,
            get_memory,
            agent_chat,
            generate_plan,
            browser_action,
            computer_action,
            toggle_vision,
            get_auth_token
        ])

        .build(tauri::generate_context!())
        .expect("error while building tauri application")
        .run(|app_handle, event| {
            if let tauri::RunEvent::Exit = event {
                // Kill the sidecar process when the app completely exits
                if let Some(child_mutex) = app_handle.try_state::<std::sync::Mutex<Option<tauri_plugin_shell::process::CommandChild>>>() {
                    if let Ok(mut lock) = child_mutex.lock() {
                        if let Some(child) = lock.take() {
                            let _ = child.kill();
                        }
                    }
                }
            }
        });
}
