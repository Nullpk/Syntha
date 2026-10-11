use std::sync::Arc;
use std::time::Duration;
use xcap::Monitor;
use reqwest::Client;
use base64::prelude::*;
use std::sync::atomic::{AtomicBool, Ordering};

pub static VISION_ENABLED: AtomicBool = AtomicBool::new(false);

// We'll run a background thread that captures the primary monitor at 1fps
pub fn start_vision_worker(_app_handle: tauri::AppHandle, _client: Arc<Client>) {
    std::thread::spawn(move || {
        println!("[Vision] Screen capture worker started");
        
        loop {
            std::thread::sleep(Duration::from_secs(1));
            
            if !VISION_ENABLED.load(Ordering::SeqCst) {
                continue;
            }
            
            // For MVP, just get the primary monitor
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
                        // Encode to base64
                        let mut cursor = std::io::Cursor::new(Vec::new());
                        if let Err(e) = image_buffer.write_to(&mut cursor, image::ImageFormat::Png) {
                            eprintln!("[Vision] Failed to encode image: {}", e);
                            continue;
                        }
                        
                        let base64_img = BASE64_STANDARD.encode(&cursor.into_inner());
                        
                        // In a full implementation, we'd send this to the Python sidecar's /vision endpoint
                        // For the MVP, we just print the byte length to prove it's capturing
                        println!("[Vision] Captured screen frame: {} bytes", base64_img.len());
                    }
                    Err(e) => {
                        eprintln!("[Vision] Failed to capture screen: {}", e);
                    }
                }
            }
        }
    });
}
