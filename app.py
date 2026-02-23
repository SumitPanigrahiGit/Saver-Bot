# Instagram Saver Bot - Personal Project
# Built because I kept losing cool Instagram posts
# Last updated: Feb 2025

from flask import Flask, request, send_file, jsonify
from twilio.twiml.messaging_response import MessagingResponse
import requests
import os
import re
import json
from datetime import datetime
from dotenv import load_dotenv

# Load environment variables - had issues with this before
load_dotenv()

app = Flask(__name__)

# Tried to get Gemini working but it's kinda flaky
try:
    import google.generativeai as genai # type: ignore
    GEMINI_KEY = os.getenv('GEMINI_API_KEY')
    if GEMINI_KEY:
        genai.configure(api_key=GEMINI_KEY)
        gemini = genai.GenerativeModel('gemini-pro')
        print("Gemini is alive!")
    else:
        print("No Gemini key found, using old method")
        gemini = None
except:
    print("Gemini import failed, using fallback")
    gemini = None

def get_instagram_info(url):
    """
    This was a pain to write. Instagram keeps changing their API
    So I made it work even if stuff breaks
    """
    print(f"Parsing: {url}")
    
    # Clean up the URL - some people send weird stuff
    if '?' in url:
        url = url.split('?')[0]
    if url.endswith('/'):
        url = url[:-1]
    
    username = "unknown_user"
    post_type = "post"
    
    # Figure out what kind of post it is
    patterns = {
        'reel': r'instagram\.com/reel/([^/]+)',
        'p': r'instagram\.com/p/([^/]+)',
        'tv': r'instagram\.com/tv/([^/]+)',
        'username': r'instagram\.com/([^/]+)'
    }
    
    for p_type, pattern in patterns.items():
        match = re.search(pattern, url)
        if match:
            if p_type in ['reel', 'p', 'tv']:
                post_type = p_type
                # Use part of the post ID as username if we can't find real one
                username = f"user_{match.group(1)[:8]}"
            else:
                username = match.group(1)
            break
    
    # Method 1: Try Instagram's oEmbed (works sometimes)
    try:
        oembed = f"https://api.instagram.com/oembed?url={url}"
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        
        r = requests.get(oembed, headers=headers, timeout=5)
        if r.status_code == 200:
            data = r.json()
            print("oEmbed worked!")
            return {
                'title': data.get('title', f'Instagram {post_type}'),
                'author': data.get('author_name', username),
                'image': data.get('thumbnail_url', ''),
                'link': url,
                'type': post_type
            }
    except:
        print("oEmbed failed, moving to next method")
    
    # Method 2: Scrape the page (Instagram hates this but whatever)
    try:
        headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36'}
        r = requests.get(url, headers=headers, timeout=5)
        
        if r.status_code == 200:
            html = r.text
            
            # Try to find the good stuff in meta tags
            title_match = re.search(r'<meta property="og:title" content="([^"]+)"', html)
            title = title_match.group(1) if title_match else None
            
            desc_match = re.search(r'<meta property="og:description" content="([^"]+)"', html)
            description = desc_match.group(1) if desc_match else None
            
            img_match = re.search(r'<meta property="og:image" content="([^"]+)"', html)
            image = img_match.group(1) if img_match else ''
            
            # Sometimes username is in the JSON data
            author_match = re.search(r'"username":"([^"]+)"', html)
            author = author_match.group(1) if author_match else username
            
            final_title = title or description or f"Instagram {post_type}"
            
            print("Got it from HTML!")
            return {
                'title': final_title,
                'author': author,
                'image': image,
                'link': url,
                'type': post_type
            }
    except:
        print("HTML parsing failed")
    
    # Method 3: Last resort - just use the URL
    print("Using basic URL info")
    return {
        'title': f"Instagram {post_type} by @{username}",
        'author': f"@{username}",
        'image': 'https://placehold.co/400x400?text=No+Image',
        'link': url,
        'type': post_type
    }

def figure_out_category(text):
    """
    Tries to use AI first, if not available uses keywords
    Been tweaking this for a while
    """
    # Try Gemini if we have it
    if gemini:
        try:
            prompt = f"""
            Look at this caption:
            "{text}"
            
            Pick one category: Fitness, Coding, Food, Travel, Design, Other
            Write one short sentence about it.
            
            Format like this:
            Cat: [category]
            Desc: [summary]
            """
            
            response = gemini.generate_content(prompt)
            result = response.text
            
            cat = "Other"
            desc = text[:100] + "..." if len(text) > 100 else text
            
            for line in result.split('\n'):
                if "Cat:" in line:
                    cat = line.replace("Cat:", "").strip()
                if "Desc:" in line:
                    desc = line.replace("Desc:", "").strip()
            
            return cat, desc
            
        except:
            print("Gemini had an error, using keywords")
    
    # Old school keyword matching
    return keyword_categorizer(text)

def keyword_categorizer(text):
    """
    My original method before trying AI
    Actually works pretty well
    """
    text_lower = text.lower()
    
    # Keywords I collected over time
    keywords = {
        'Fitness': [
            'workout', 'gym', 'exercise', 'fitness', 'training', 'muscle',
            'yoga', 'cardio', 'strength', 'health', 'fit', 'leg day',
            'protein', 'gains', 'squat', 'deadlift'
        ],
        'Coding': [
            'code', 'python', 'javascript', 'programming', 'developer',
            'coding', 'software', 'app', 'web', 'github', 'react',
            'debug', 'function', 'variable', 'algorithm', 'api'
        ],
        'Food': [
            'recipe', 'food', 'cook', 'bake', 'restaurant', 'meal',
            'dinner', 'lunch', 'breakfast', 'chef', 'cuisine', 'tasty',
            'yummy', 'eating', 'kitchen', 'baking'
        ],
        'Travel': [
            'travel', 'trip', 'vacation', 'hotel', 'beach', 'mountain',
            'visit', 'tour', 'holiday', 'adventure', 'wanderlust',
            'exploring', 'flight', 'destination'
        ],
        'Design': [
            'design', 'art', 'draw', 'paint', 'creative', 'graphic',
            'illustration', 'sketch', 'artist', 'photoshop', 'figma',
            'ui', 'ux', 'typography', 'color', 'layout'
        ]
    }
    
    # Check each category
    for cat, words in keywords.items():
        if any(word in text_lower for word in words):
            summary = make_summary(text, cat)
            return cat, summary
    
    # Nothing matched
    return 'Other', make_summary(text, 'Other')

def make_summary(text, category):
    """Creates a readable summary without AI"""
    if not text:
        return f"New {category.lower()} post"
    
    # Clean up the text a bit
    text = re.sub(r'#\w+', '', text)
    text = re.sub(r'@\w+', '', text)
    text = re.sub(r'http\S+', '', text)
    
    # Get first sentence or first bit
    sentences = re.split(r'[.!?]+', text)
    first = sentences[0].strip()
    
    if first and len(first) > 10:
        if len(first) > 100:
            return first[:97] + "..."
        return first
    elif len(text) > 100:
        return text[:97] + "..."
    elif text:
        return text
    else:
        return f"New {category.lower()} post"

# Simple JSON storage - works fine for now
STORAGE_FILE = 'my_posts.json'

def save_to_file(post_data):
    """Saves post to json file"""
    try:
        # Read existing
        try:
            with open(STORAGE_FILE, 'r') as f:
                posts = json.load(f)
        except:
            posts = []
        
        # Add new
        posts.append(post_data)
        
        # Write back
        with open(STORAGE_FILE, 'w') as f:
            json.dump(posts, f, indent=2)
        
        return True
    except Exception as e:
        print(f"Save error: {e}")
        return False

def load_posts():
    """Loads all saved posts"""
    try:
        with open(STORAGE_FILE, 'r') as f:
            return json.load(f)
    except:
        return []

@app.route('/webhook', methods=['POST'])
def webhook():
    """Main webhook for WhatsApp"""
    msg_text = request.values.get('Body', '').strip()
    sender = request.values.get('From', '')
    
    print(f"\nGot message: {msg_text}")
    print(f"From: {sender}")
    
    resp = MessagingResponse()
    msg = resp.message()
    
    # Check if it's an Instagram link
    if 'instagram.com' in msg_text:
        msg.body("Cool, processing your link...")
        
        # Get post info
        post_info = get_instagram_info(msg_text)
        
        # Categorize it
        category, summary = figure_out_category(post_info['title'])
        
        # Prepare data
        post_data = {
            'id': datetime.now().strftime('%Y%m%d%H%M%S'),
            'url': post_info['link'],
            'title': post_info['title'],
            'author': post_info['author'],
            'image': post_info['image'],
            'category': category,
            'summary': summary,
            'user': sender,
            'saved_at': datetime.now().isoformat(),
            'type': post_info.get('type', 'post')
        }
        
        # Save it
        if save_to_file(post_data):
            msg.body(f"""✅ Saved to {category}!
{summary}
By: {post_info['author']}
View all: {request.host_url}""")
        else:
            msg.body(f"""Got it but couldn't save!
{summary}
Category: {category}""")
    
    elif 'twitter.com' in msg_text or 'x.com' in msg_text:
        msg.body("Twitter support coming soon! Instagram only for now.")
    
    else:
        msg.body("""Send me Instagram links and I'll save them!
Example: https://www.instagram.com/p/xxx""")
    
    return str(resp)

# API endpoints - might add more later
@app.route('/api/posts', methods=['GET'])
def get_posts():
    """Returns all posts"""
    posts = load_posts()
    posts.sort(key=lambda x: x.get('saved_at', ''), reverse=True)
    return jsonify(posts)

@app.route('/api/posts/<category>', methods=['GET'])
def filter_by_category(category):
    """Filter posts by category"""
    posts = load_posts()
    filtered = [p for p in posts if p.get('category', '').lower() == category.lower()]
    filtered.sort(key=lambda x: x.get('saved_at', ''), reverse=True)
    return jsonify(filtered)

@app.route('/api/search', methods=['GET'])
def search():
    """Search posts"""
    query = request.args.get('q', '').lower()
    posts = load_posts()
    
    if not query:
        return jsonify(posts)
    
    results = []
    for post in posts:
        if (query in post.get('title', '').lower() or
            query in post.get('summary', '').lower() or
            query in post.get('author', '').lower()):
            results.append(post)
    
    results.sort(key=lambda x: x.get('saved_at', ''), reverse=True)
    return jsonify(results)

@app.route('/api/random', methods=['GET'])
def random_post():
    """Get random post"""
    import random
    posts = load_posts()
    if posts:
        return jsonify(random.choice(posts))
    return jsonify({'error': 'No posts yet'}), 404

@app.route('/')
def home():
    """Main page"""
    try:
        return send_file('index.html')
    except:
        return """
        <html>
        <head><title>Instagram Saver</title></head>
        <body style="font-family: Arial; padding: 20px;">
            <h1>📱 Instagram Saver Bot</h1>
            <p>Send Instagram links to WhatsApp and they show up here.</p>
            <p><a href="/dashboard">View saved posts</a></p>
        </body>
        </html>
        """

@app.route('/dashboard')
def dashboard():
    """Simple dashboard"""
    posts = load_posts()
    
    # Count categories
    categories = {}
    for post in posts:
        cat = post.get('category', 'Other')
        categories[cat] = categories.get(cat, 0) + 1
    
    html = """
    <html>
    <head>
        <title>My Saved Posts</title>
        <style>
            body { font-family: Arial; background: #f0f2f5; margin: 0; padding: 20px; }
            .container { max-width: 1200px; margin: 0 auto; }
            h1 { color: #1a1a1a; }
            .stats { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 15px; margin: 30px 0; }
            .stat-box { background: white; padding: 20px; border-radius: 8px; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .number { font-size: 32px; font-weight: bold; color: #0066cc; }
            .posts { display: grid; grid-template-columns: repeat(auto-fill, minmax(300px, 1fr)); gap: 20px; }
            .post-card { background: white; border-radius: 8px; overflow: hidden; box-shadow: 0 2px 4px rgba(0,0,0,0.1); }
            .post-card img { width: 100%; height: 200px; object-fit: cover; }
            .post-info { padding: 15px; }
            .cat-tag { display: inline-block; padding: 4px 8px; background: #0066cc; color: white; border-radius: 4px; font-size: 12px; margin-bottom: 8px; }
            .cat-tag.Fitness { background: #22c55e; }
            .cat-tag.Coding { background: #3b82f6; }
            .cat-tag.Food { background: #eab308; color: black; }
            .cat-tag.Travel { background: #f97316; }
            .cat-tag.Design { background: #a855f7; }
        </style>
    </head>
    <body>
        <div class="container">
            <h1>📚 My Saved Posts</h1>
            
            <div class="stats">
                <div class="stat-box">
                    <div class="number">""" + str(len(posts)) + """</div>
                    <div>Total Posts</div>
                </div>
    """
    
    for cat, count in categories.items():
        html += f"""
                <div class="stat-box">
                    <div class="number">{count}</div>
                    <div>{cat}</div>
                </div>
        """
    
    html += """
            </div>
            
            <div class="posts">
    """
    
    for post in posts[-20:]:  # Show last 20
        cat = post.get('category', 'Other')
        html += f"""
                <div class="post-card">
                    <img src="{post.get('image', 'https://placehold.co/400x400?text=No+Image')}" onerror="this.src='https://placehold.co/400x400?text=Error'">
                    <div class="post-info">
                        <span class="cat-tag {cat}">{cat}</span>
                        <h3>{post.get('title', 'Untitled')[:50]}</h3>
                        <p style="color: #666;">{post.get('summary', 'No summary')[:100]}</p>
                        <p style="color: #888; font-size: 14px;">By: {post.get('author', 'Unknown')}</p>
                        <a href="{post.get('url', '#')}" target="_blank" style="color: #0066cc;">View on Instagram →</a>
                    </div>
                </div>
        """
    
    html += """
            </div>
        </div>
    </body>
    </html>
    """
    
    return html

@app.route('/status')
def status():
    """Check if bot is working"""
    return jsonify({
        'running': True,
        'posts': len(load_posts()),
        'gemini': 'yes' if gemini else 'no',
        'time': datetime.now().isoformat()
    })

if __name__ == '__main__':
    print("\n" + "="*50)
    print("Starting Instagram Saver Bot")
    print("="*50)
    print(f"Posts saved: {len(load_posts())}")
    print(f"Using Gemini: {'Yes' if gemini else 'No'}")
    print(f"Dashboard: http://localhost:5000")
    print(f"Webhook: http://localhost:5000/webhook")
    print("="*50 + "\n")
    
    app.run(debug=True, port=5000)