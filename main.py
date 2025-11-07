# url_shortener_poc.py
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import RedirectResponse, HTMLResponse, JSONResponse
from pydantic import BaseModel, HttpUrl
from typing import Optional, Dict, List
from datetime import datetime
import random
import string
import re

app = FastAPI(title="URL Shortener with Platform Tracking", version="1.0.0")

# In-memory storage (use database in production)
url_database = {}
click_analytics = []

# Pydantic Models
class URLCreateRequest(BaseModel):
    destination_url: HttpUrl
    custom_code: Optional[str] = None
    campaign_name: Optional[str] = None

class URLCreateResponse(BaseModel):
    short_code: str
    short_url: str
    destination_url: str
    created_at: str
    campaign_name: Optional[str] = None

class ClickAnalytics(BaseModel):
    click_id: int
    short_code: str
    platform: str
    platform_type: str
    device: str
    browser: str
    referer: Optional[str]
    user_agent: str
    ip: str
    city: Optional[str]
    country: Optional[str]
    timestamp: str

# Helper Functions
def generate_short_code(length=6):
    """Generate random short code"""
    characters = string.ascii_letters + string.digits
    return ''.join(random.choice(characters) for _ in range(length))

def detect_platform_from_referer(referer: Optional[str]) -> tuple:
    """Detect platform from HTTP Referer header"""
    if not referer:
        return "Direct/Unknown", "Direct"
    
    referer_lower = referer.lower()
    
    # Social Media Platforms
    if 'instagram.com' in referer_lower or 'l.instagram.com' in referer_lower:
        return "Instagram", "Social Media"
    elif 'facebook.com' in referer_lower or 'fb.com' in referer_lower or 'lm.facebook.com' in referer_lower:
        return "Facebook", "Social Media"
    elif 'twitter.com' in referer_lower or 't.co' in referer_lower or 'x.com' in referer_lower:
        return "Twitter/X", "Social Media"
    elif 'linkedin.com' in referer_lower or 'lnkd.in' in referer_lower:
        return "LinkedIn", "Social Media"
    elif 'pinterest.com' in referer_lower or 'pin.it' in referer_lower:
        return "Pinterest", "Social Media"
    elif 'tiktok.com' in referer_lower:
        return "TikTok", "Social Media"
    elif 'snapchat.com' in referer_lower:
        return "Snapchat", "Social Media"
    elif 'reddit.com' in referer_lower:
        return "Reddit", "Social Media"
    
    # Messaging Apps
    elif 'whatsapp' in referer_lower or 'wa.me' in referer_lower:
        return "WhatsApp", "Messaging"
    elif 'telegram' in referer_lower or 't.me' in referer_lower:
        return "Telegram", "Messaging"
    elif 'slack.com' in referer_lower:
        return "Slack", "Messaging"
    
    # Email Platforms
    elif 'mail.google.com' in referer_lower or 'gmail' in referer_lower:
        return "Gmail", "Email"
    elif 'outlook.com' in referer_lower or 'outlook.live.com' in referer_lower:
        return "Outlook", "Email"
    elif 'yahoo.com' in referer_lower or 'mail.yahoo' in referer_lower:
        return "Yahoo Mail", "Email"
    
    # Search Engines
    elif 'google.com' in referer_lower or 'google.co' in referer_lower:
        return "Google Search", "Search Engine"
    elif 'bing.com' in referer_lower:
        return "Bing Search", "Search Engine"
    
    # Other
    elif 'youtube.com' in referer_lower or 'youtu.be' in referer_lower:
        return "YouTube", "Video Platform"
    
    return "Other Website", "Web"

def detect_platform_from_user_agent(user_agent: str) -> tuple:
    """Detect platform from User-Agent string"""
    if not user_agent:
        return "Unknown", "Unknown"
    
    ua_lower = user_agent.lower()
    
    # Mobile Apps
    if 'whatsapp' in ua_lower:
        return "WhatsApp", "Messaging"
    elif 'instagram' in ua_lower and 'fban' not in ua_lower:
        return "Instagram", "Social Media"
    elif 'fban' in ua_lower or 'fbav' in ua_lower or 'fb_iab' in ua_lower:
        return "Facebook", "Social Media"
    elif 'linkedin' in ua_lower:
        return "LinkedIn", "Social Media"
    elif 'twitter' in ua_lower:
        return "Twitter/X", "Social Media"
    elif 'telegram' in ua_lower:
        return "Telegram", "Messaging"
    elif 'snapchat' in ua_lower:
        return "Snapchat", "Social Media"
    elif 'tiktok' in ua_lower:
        return "TikTok", "Social Media"
    elif 'pinterest' in ua_lower:
        return "Pinterest", "Social Media"
    
    # Email Clients
    elif 'gsa/' in ua_lower:  # Gmail app
        return "Gmail", "Email"
    elif 'outlook' in ua_lower:
        return "Outlook", "Email"
    
    return None, None

def detect_device(user_agent: str) -> str:
    """Detect device type"""
    if not user_agent:
        return "Unknown"
    
    ua_lower = user_agent.lower()
    
    if 'mobile' in ua_lower or 'android' in ua_lower or 'iphone' in ua_lower:
        return "Mobile"
    elif 'tablet' in ua_lower or 'ipad' in ua_lower:
        return "Tablet"
    else:
        return "Desktop"

def detect_browser(user_agent: str) -> str:
    """Detect browser"""
    if not user_agent:
        return "Unknown"
    
    ua_lower = user_agent.lower()
    
    # In-app browsers
    if 'instagram' in ua_lower:
        return "Instagram In-App"
    elif 'fban' in ua_lower or 'fbav' in ua_lower:
        return "Facebook In-App"
    elif 'whatsapp' in ua_lower:
        return "WhatsApp In-App"
    elif 'linkedin' in ua_lower:
        return "LinkedIn In-App"
    
    # Regular browsers
    elif 'edg/' in ua_lower:
        return "Microsoft Edge"
    elif 'chrome' in ua_lower and 'edg' not in ua_lower:
        return "Chrome"
    elif 'safari' in ua_lower and 'chrome' not in ua_lower:
        return "Safari"
    elif 'firefox' in ua_lower:
        return "Firefox"
    elif 'opera' in ua_lower or 'opr/' in ua_lower:
        return "Opera"
    
    return "Other Browser"

def combine_platform_detection(referer: Optional[str], user_agent: str) -> tuple:
    """Combine referer and user-agent detection for best accuracy"""
    # Try user-agent first (more reliable for apps)
    platform_ua, type_ua = detect_platform_from_user_agent(user_agent)
    
    # Try referer
    platform_ref, type_ref = detect_platform_from_referer(referer)
    
    # User-agent detection takes priority for mobile apps
    if platform_ua and platform_ua not in ["Unknown", None]:
        return platform_ua, type_ua
    
    # Fallback to referer
    if platform_ref and platform_ref != "Direct/Unknown":
        return platform_ref, type_ref
    
    return "Direct/Unknown", "Direct"

# API Endpoints

@app.post("/shorten", response_model=URLCreateResponse)
async def create_short_url(request: URLCreateRequest):
    """
    Create a shortened URL
    
    Example:
    {
        "destination_url": "https://www.flipkart.com/product/xyz",
        "custom_code": "flipkart-deal",
        "campaign_name": "Summer Sale 2025"
    }
    """
    # Generate or use custom short code
    if request.custom_code:
        short_code = request.custom_code
        # Check if already exists
        if short_code in url_database:
            raise HTTPException(status_code=400, detail="Custom code already exists")
    else:
        # Generate random code
        while True:
            short_code = generate_short_code()
            if short_code not in url_database:
                break
    
    # Store in database
    url_database[short_code] = {
        "destination_url": str(request.destination_url),
        "campaign_name": request.campaign_name,
        "created_at": datetime.now().isoformat(),
        "click_count": 0
    }
    
    # Return response
    short_url = f"http://localhost:8000/{short_code}"
    
    return URLCreateResponse(
        short_code=short_code,
        short_url=short_url,
        destination_url=str(request.destination_url),
        created_at=url_database[short_code]["created_at"],
        campaign_name=request.campaign_name
    )

@app.get("/{short_code}")
async def redirect_to_destination(short_code: str, request: Request):
    """
    Redirect shortened URL to destination and track analytics
    """
    # Check if short code exists
    if short_code not in url_database:
        raise HTTPException(status_code=404, detail="Short URL not found")
    
    # Get URL data
    url_data = url_database[short_code]
    destination = url_data["destination_url"]
    
    # Extract tracking data
    referer = request.headers.get("referer") or request.headers.get("Referer")
    user_agent = request.headers.get("user-agent", "")
    client_ip = request.client.host
    
    # Detect platform
    platform, platform_type = combine_platform_detection(referer, user_agent)
    device = detect_device(user_agent)
    browser = detect_browser(user_agent)
    
    # Store click analytics
    click_data = {
        "click_id": len(click_analytics) + 1,
        "short_code": short_code,
        "platform": platform,
        "platform_type": platform_type,
        "device": device,
        "browser": browser,
        "referer": referer,
        "user_agent": user_agent,
        "ip": client_ip,
        "city": None,  # You can integrate with your geolocation service
        "country": None,
        "timestamp": datetime.now().isoformat()
    }
    
    click_analytics.append(click_data)
    
    # Increment click count
    url_database[short_code]["click_count"] += 1
    
    # Redirect to destination
    return RedirectResponse(url=destination, status_code=302)

@app.get("/analytics/{short_code}")
async def get_analytics(short_code: str):
    """
    Get analytics for a specific short URL
    """
    if short_code not in url_database:
        raise HTTPException(status_code=404, detail="Short URL not found")
    
    # Get all clicks for this short code
    clicks = [c for c in click_analytics if c["short_code"] == short_code]
    
    # Calculate platform breakdown
    platform_breakdown = {}
    device_breakdown = {}
    
    for click in clicks:
        # Platform count
        platform = click["platform"]
        platform_breakdown[platform] = platform_breakdown.get(platform, 0) + 1
        
        # Device count
        device = click["device"]
        device_breakdown[device] = device_breakdown.get(device, 0) + 1
    
    # Sort by count
    platform_breakdown = dict(sorted(platform_breakdown.items(), key=lambda x: x[1], reverse=True))
    device_breakdown = dict(sorted(device_breakdown.items(), key=lambda x: x[1], reverse=True))
    
    return {
        "short_code": short_code,
        "destination_url": url_database[short_code]["destination_url"],
        "campaign_name": url_database[short_code].get("campaign_name"),
        "created_at": url_database[short_code]["created_at"],
        "total_clicks": len(clicks),
        "platform_breakdown": platform_breakdown,
        "device_breakdown": device_breakdown,
        "recent_clicks": clicks[-10:]  # Last 10 clicks
    }

@app.get("/analytics/{short_code}/detailed")
async def get_detailed_analytics(short_code: str):
    """
    Get detailed click-by-click analytics
    """
    if short_code not in url_database:
        raise HTTPException(status_code=404, detail="Short URL not found")
    
    clicks = [c for c in click_analytics if c["short_code"] == short_code]
    
    return {
        "short_code": short_code,
        "total_clicks": len(clicks),
        "all_clicks": clicks
    }

@app.get("/urls/list")
async def list_all_urls():
    """
    List all shortened URLs
    """
    urls = []
    for short_code, data in url_database.items():
        click_count = len([c for c in click_analytics if c["short_code"] == short_code])
        urls.append({
            "short_code": short_code,
            "short_url": f"http://localhost:8000/{short_code}",
            "destination_url": data["destination_url"],
            "campaign_name": data.get("campaign_name"),
            "created_at": data["created_at"],
            "click_count": click_count
        })
    
    return {"urls": urls}

@app.get("/demo", response_class=HTMLResponse)
async def demo_page():
    """
    Interactive demo page for creating and testing short URLs
    """
    html_content = """
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>URL Shortener with Platform Tracking</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }
        .container {
            max-width: 900px;
            margin: 0 auto;
            background: white;
            border-radius: 12px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            padding: 40px;
        }
        h1 {
            color: #333;
            margin-bottom: 10px;
            font-size: 28px;
        }
        .subtitle {
            color: #666;
            margin-bottom: 30px;
            font-size: 14px;
        }
        .form-group {
            margin-bottom: 20px;
        }
        label {
            display: block;
            margin-bottom: 8px;
            font-weight: 600;
            color: #333;
            font-size: 14px;
        }
        input, textarea {
            width: 100%;
            padding: 12px;
            border: 2px solid #e0e0e0;
            border-radius: 8px;
            font-size: 14px;
            transition: border-color 0.3s;
        }
        input:focus, textarea:focus {
            outline: none;
            border-color: #667eea;
        }
        button {
            padding: 12px 24px;
            border: none;
            border-radius: 8px;
            font-size: 14px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s ease;
        }
        .btn-primary {
            background: #667eea;
            color: white;
            width: 100%;
        }
        .btn-primary:hover {
            background: #5568d3;
            transform: translateY(-2px);
            box-shadow: 0 4px 12px rgba(102,126,234,0.4);
        }
        .result {
            margin-top: 30px;
            padding: 20px;
            background: #f8f9fa;
            border-radius: 8px;
            display: none;
        }
        .result.show {
            display: block;
        }
        .short-url {
            background: white;
            padding: 15px;
            border-radius: 6px;
            margin: 15px 0;
            font-family: monospace;
            font-size: 16px;
            color: #667eea;
            word-break: break-all;
            border: 2px dashed #667eea;
        }
        .copy-btn {
            background: #4CAF50;
            color: white;
            padding: 8px 16px;
            border-radius: 6px;
            font-size: 12px;
            margin-top: 10px;
        }
        .info {
            background: #e3f2fd;
            padding: 15px;
            border-radius: 8px;
            margin-top: 20px;
            border-left: 4px solid #1976d2;
        }
        .analytics-link {
            display: inline-block;
            margin-top: 15px;
            color: #667eea;
            text-decoration: none;
            font-weight: 600;
        }
    </style>
</head>
<body>
    <div class="container">
        <h1>🔗 URL Shortener with Platform Tracking</h1>
        <p class="subtitle">Create short URLs and track which platforms users click from</p>

        <div class="form-group">
            <label>Destination URL *</label>
            <input type="url" id="destinationUrl" placeholder="https://www.flipkart.com/product/xyz" required>
        </div>

        <div class="form-group">
            <label>Custom Short Code (optional)</label>
            <input type="text" id="customCode" placeholder="flipkart-deal">
        </div>

        <div class="form-group">
            <label>Campaign Name (optional)</label>
            <input type="text" id="campaignName" placeholder="Summer Sale 2025">
        </div>

        <button class="btn-primary" onclick="createShortUrl()">✨ Create Short URL</button>

        <div class="result" id="result">
            <h3 style="margin-bottom: 15px; color: #333;">🎉 Short URL Created!</h3>
            <div class="short-url" id="shortUrl"></div>
            <button class="copy-btn" onclick="copyToClipboard()">📋 Copy URL</button>
            <a class="analytics-link" id="analyticsLink" href="#" target="_blank">📊 View Analytics</a>
            
            <div class="info">
                <strong>📱 Test Platform Detection:</strong><br>
                Share this URL on WhatsApp, Instagram, Facebook, etc., and click it to see platform tracking in action!
            </div>
        </div>
    </div>

    <script>
        async function createShortUrl() {
            const destinationUrl = document.getElementById('destinationUrl').value;
            const customCode = document.getElementById('customCode').value;
            const campaignName = document.getElementById('campaignName').value;

            if (!destinationUrl) {
                alert('Please enter a destination URL');
                return;
            }

            try {
                const response = await fetch('/shorten', {
                    method: 'POST',
                    headers: {'Content-Type': 'application/json'},
                    body: JSON.stringify({
                        destination_url: destinationUrl,
                        custom_code: customCode || null,
                        campaign_name: campaignName || null
                    })
                });

                if (!response.ok) {
                    const error = await response.json();
                    alert('Error: ' + error.detail);
                    return;
                }

                const data = await response.json();
                
                document.getElementById('shortUrl').textContent = data.short_url;
                document.getElementById('analyticsLink').href = `/analytics/${data.short_code}`;
                document.getElementById('result').classList.add('show');

            } catch (error) {
                alert('Error creating short URL: ' + error.message);
            }
        }

        function copyToClipboard() {
            const shortUrl = document.getElementById('shortUrl').textContent;
            navigator.clipboard.writeText(shortUrl).then(() => {
                alert('✅ Short URL copied to clipboard!');
            });
        }
    </script>
</body>
</html>
    """
    return HTMLResponse(content=html_content)

@app.get("/")
async def root():
    """
    Health check and API overview
    """
    return {
        "status": "healthy",
        "service": "URL Shortener with Platform Tracking POC",
        "version": "1.0.0",
        "endpoints": {
            "GET /demo": "Interactive demo page (OPEN THIS IN BROWSER)",
            "POST /shorten": "Create shortened URL",
            "GET /{short_code}": "Redirect to destination (tracks platform)",
            "GET /analytics/{short_code}": "View analytics for short URL",
            "GET /analytics/{short_code}/detailed": "Detailed click-by-click data",
            "GET /urls/list": "List all shortened URLs"
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
