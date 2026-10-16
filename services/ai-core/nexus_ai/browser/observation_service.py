import re
import json
import logging
from typing import Dict, Any, List, Optional
from playwright.async_api import Page
from nexus_ai.browser.browser_security import browser_security

logger = logging.getLogger("nexus.browser.observation")

class ObservationService:
    """
    Parses web page state into clean, dense, structured representations
    for the autonomous agent's OBSERVE-DECIDE-ACT loop.
    Extracts interactive elements, accessibility trees, and text summaries.
    """
    async def get_page_summary(self, page: Page, max_text_chars: int = 3000) -> Dict[str, Any]:
        """
        Gathers comprehensive page observation:
        URL, title, interactive elements, text summary, and accessibility snapshot.
        """
        title = await page.title()
        url = page.url

        # 1. Extract interactive elements with bounding boxes and semantic descriptors
        interactive_js = """
        () => {
            const elements = [];
            const candidates = document.querySelectorAll('button, a, input, select, textarea, [role="button"], [role="link"], [tabindex="0"]');
            
            let idCounter = 1;
            for (const el of candidates) {
                // Check visibility
                const rect = el.getBoundingClientRect();
                const style = window.getComputedStyle(el);
                if (
                    rect.width <= 0 || rect.height <= 0 ||
                    style.visibility === 'hidden' || style.display === 'none' ||
                    style.opacity === '0'
                ) {
                    continue;
                }

                // Gather label/text
                let label = el.innerText || el.getAttribute('aria-label') || el.getAttribute('placeholder') || el.getAttribute('value') || el.title || '';
                label = label.trim().replace(/\\s+/g, ' ').substring(0, 80);

                const tag = el.tagName.toLowerCase();
                const type = el.getAttribute('type') || '';
                const role = el.getAttribute('role') || tag;
                const href = el.getAttribute('href') || '';
                
                // Construct a compact stable selector
                let selector = '';
                if (el.id) {
                    selector = `#${el.id}`;
                } else if (el.name) {
                    selector = `${tag}[name="${el.name}"]`;
                } else if (label && (tag === 'button' || tag === 'a')) {
                    selector = `${tag}:has-text("${label.substring(0, 30)}")`;
                } else {
                    selector = `${tag}:nth-of-type(${idCounter})`;
                }

                elements.push({
                    ref_id: `@e${idCounter}`,
                    tag: tag,
                    role: role,
                    type: type,
                    label: label,
                    selector: selector,
                    href: href ? href.substring(0, 100) : null,
                    bounds: {
                        x: Math.round(rect.x),
                        y: Math.round(rect.y),
                        width: Math.round(rect.width),
                        height: Math.round(rect.height)
                    }
                });
                idCounter++;
                if (idCounter > 60) break; // Cap at 60 top interactive elements
            }
            return elements;
        }
        """
        try:
            interactive_elements = await page.evaluate(interactive_js)
        except Exception as e:
            logger.warning(f"Error extracting interactive elements: {e}")
            interactive_elements = []

        # 2. Extract clean page text content
        try:
            raw_text = await page.inner_text("body", timeout=3000)
            # Normalize whitespace
            clean_text = re.sub(r'\n{3,}', '\n\n', raw_text.strip())
            truncated_text = clean_text[:max_text_chars]
        except Exception as e:
            truncated_text = f"[Error reading body text: {e}]"

        # 3. Sanitize text observation against prompt injection
        sanitized_text = browser_security.sanitize_web_observation(truncated_text)

        # 4. Accessibility tree snapshot if supported
        try:
            ax_tree = await page.accessibility.snapshot()
        except Exception:
            ax_tree = None

        return {
            "title": title,
            "url": url,
            "interactive_elements_count": len(interactive_elements),
            "interactive_elements": interactive_elements,
            "text_summary": sanitized_text,
            "accessibility_tree": ax_tree
        }

    def format_agent_observation(self, summary: Dict[str, Any]) -> str:
        """
        Produces a high-density, agent-readable text block summarizing the current web page.
        """
        lines = [
            f"=== BROWSER OBSERVATION ===",
            f"Page Title: {summary.get('title', 'Untitled')}",
            f"Current URL: {summary.get('url', 'about:blank')}",
            "",
            "INTERACTIVE ELEMENTS (Use selector or ref_id to interact):"
        ]

        elements = summary.get("interactive_elements", [])
        if not elements:
            lines.append("  (No interactive elements detected)")
        else:
            for el in elements[:35]: # Present top 35 elements directly
                label_str = f"\"{el['label']}\"" if el.get("label") else "<no text>"
                href_str = f" -> {el['href']}" if el.get("href") else ""
                lines.append(f"  {el['ref_id']} [{el['role'].upper()}] {label_str} | selector: {el['selector']}{href_str}")

        lines.append("")
        lines.append("PAGE CONTENT SUMMARY:")
        lines.append(summary.get("text_summary", ""))
        lines.append("===========================")

        return "\n".join(lines)

# Global default observation service
observation_service = ObservationService()
