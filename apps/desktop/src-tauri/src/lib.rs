use tauri::Manager;

pub mod db;
pub mod ai;

#[tauri::command]
async fn get_conversations(
    _pool: tauri::State<'_, sqlx::SqlitePool>,
) -> Result<Vec<String>, String> {
    // For now, just return a mock
    Ok(vec!["Welcome to Nexus AI".into()])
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
    tauri::async_runtime::spawn(async move {
        let _ = ai::chat_stream(app, &client, request, &provider_id, &event_id).await;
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

#[cfg_attr(mobile, tauri::mobile_entry_point)]
pub fn run() {
    tauri::Builder::default()
        .runtime(tauri_runtime_wry::Wry::default())
        .setup(|app| {
            if cfg!(debug_assertions) {
                app.handle().plugin(
                    tauri_plugin_log::Builder::default()
                        .level(log::LevelFilter::Info)
                        .build(),
                )?;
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

            app.manage(pool);
            app.manage(reqwest::Client::new());

            Ok(())
        })
        .invoke_handler(tauri::generate_handler![
            get_conversations,
            send_chat_message,
            list_models,
            index_directory,
            search_rag
        ])
        .run(tauri::generate_context!())
        .expect("error while building tauri application");
}
