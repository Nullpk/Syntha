use std::sync::Arc;
use std::time::Duration;
use xcap::Monitor;
use reqwest::Client;
use base64::prelude::*;
use std::sync::atomic::{AtomicBool, Ordering};

pub static VISION_ENABLED: AtomicBool = AtomicBool::new(false);

// We'll run a background thread that captures the primary monitor at 1fps
pub fn start_vision_worker(_app_handle: tauri::AppHandle, client: Arc<Client>) {
    std::thread::spawn(move || {
        println!("[Vision] Screen capture worker started");
        
        loop {
            std::thread::sleep(Duration::from_secs(1));
            
            if !VISION_ENABLED.load(Ordering::SeqCst) {
                continue;
            }
            
            // Get available monitors
            let monitors = match Monitor::all() {
                Ok(m) => m,
                Err(e) => {
                    eprintln!("[Vision] Failed to get monitors: {}", e);
                    continue;
                }
            };
            
            if let Some(monitor) = monitors.first() {
                match monitor.capture_image() {
                    Ok(image_buffer) => {
                        // Encode to base64 PNG
                        let mut cursor = std::io::Cursor::new(Vec::new());
                        if let Err(e) = image_buffer.write_to(&mut cursor, image::ImageFormat::Png) {
                            eprintln!("[Vision] Failed to encode image: {}", e);
                            continue;
                        }
                        
                        let base64_img = BASE64_STANDARD.encode(&cursor.into_inner());
                        
                        // Send frame asynchronously to the Python sidecar /vision/frame endpoint
                        let c = client.clone();
                        let payload = serde_json::json!({
                            "base64_image": base64_img
                        });
                        
                        tauri::async_runtime::spawn(async move {
                            let resp = c.post("http://127.0.0.1:8000/vision/frame")
                                .json(&payload)
                                .send()
                                .await;
                            match resp {
                                Ok(r) => {
                                    if !r.status().is_success() {
                                        eprintln!("[Vision] Sidecar rejected frame with status: {}", r.status());
                                    }
                                }
                                Err(e) => {
                                    // Silent debug or throttled log so we don't spam if sidecar is still booting
                                    eprintln!("[Vision] Could not send frame to sidecar: {}", e);
                                }
                            }
                        });
                    }
                    Err(e) => {
                        eprintln!("[Vision] Failed to capture screen: {}", e);
                    }
                }
            }
        }
    });
}
