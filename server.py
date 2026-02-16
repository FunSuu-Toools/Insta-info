import os
import instaloader
from instaloader import Profile
from fastapi import FastAPI, Request, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
from collections import Counter
from datetime import datetime
from database import SessionLocal, engine
from models import Base, Search

# -----------------------------
# DATABASE INIT
# -----------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(title="Instagram SaaS API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# -----------------------------
# INSTAGRAM ACCOUNTS
# -----------------------------

ACCOUNTS = [
    {"username": "funstoolinstaacc1", "password": "FunSToolInstaAccPass1"},
    {"username": "funstoolinstaacc2", "password": "FunSToolInstaAccPass1"},
    {"username": "funstoolinstaacc3", "password": "FunSToolInstaAccPass1"},
]

CURRENT_INDEX_FILE = "last_used_account.txt"

# -----------------------------
# HELPER FUNCTIONS
# -----------------------------

def verify_api_key(api_key: str):
    if not os.path.exists("api_keys.txt"):
        raise HTTPException(status_code=500, detail="API key file missing")

    with open("api_keys.txt", "r") as f:
        valid_keys = [k.strip() for k in f.readlines() if k.strip()]

    if api_key not in valid_keys:
        raise HTTPException(status_code=403, detail="Invalid API Key")


def get_next_account():
    if not os.path.exists(CURRENT_INDEX_FILE):
        with open(CURRENT_INDEX_FILE, "w") as f:
            f.write("0")

    with open(CURRENT_INDEX_FILE, "r") as f:
        content = f.read().strip()
        index = int(content) if content else 0

    index = index % len(ACCOUNTS)
    next_index = (index + 1) % len(ACCOUNTS)

    with open(CURRENT_INDEX_FILE, "w") as f:
        f.write(str(next_index))

    return ACCOUNTS[index]


def login_account(account):
    loader = instaloader.Instaloader(sleep=True, quiet=True)

    session_file = f"insta_session_{account['username']}"

    try:
        if os.path.exists(session_file):
            loader.load_session_from_file(account["username"], session_file)
        else:
            loader.login(account["username"], account["password"])
            loader.save_session_to_file(session_file)

        return loader

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Login failed: {str(e)}")


# -----------------------------
# PROFILE ENDPOINT
# -----------------------------

@app.get("/api/profile/{username}")
def get_profile(username: str, request: Request, x_api_key: str = Header(...)):

    verify_api_key(x_api_key)

    account = get_next_account()
    loader = login_account(account)

    try:
        profile = Profile.from_username(loader.context, username)
    except Exception:
        raise HTTPException(status_code=404, detail="Profile not found or Instagram blocked request")

    # Save search to DB
    db: Session = SessionLocal()
    db.add(Search(
        searched_username=username,
        requester_ip=request.client.host,
        timestamp=datetime.utcnow()
    ))
    db.commit()
    db.close()

    return {
        "profile_info": {
            "username": profile.username,
            "user_id": profile.userid,
            "full_name": profile.full_name,
            "bio": profile.biography,
            "bio_hashtags": len(profile.biography_hashtags),
            "business_category": getattr(profile, "business_category_name", None),
            "external_url": getattr(profile, "external_url", None),
            "pronouns": getattr(profile, "pronouns", None)
        },
        "stats": {
            "followers": profile.followers,
            "following": profile.followees,
            "posts": profile.mediacount,
            "engagement_ratio": round(profile.followers / (profile.followees + 1), 2)
        },
        "account_status": {
            "private": profile.is_private,
            "verified": profile.is_verified,
            "business": profile.is_business_account,
            "joined_recently": getattr(profile, "is_joined_recently", None),
            "ar_effects": getattr(profile, "has_ar_effects", None),
            "music_profile": getattr(profile, "has_music_on_profile", None),
            "highlights": profile.has_highlight_reels,
            "guides": getattr(profile, "has_guides", None),
            "facebook_page": getattr(profile, "connected_fb_page", None)
        },
        "media": {
            "profile_picture": profile.profile_pic_url
        }
    }


# -----------------------------
# ANALYTICS ENDPOINT
# -----------------------------

@app.get("/api/analytics")
def analytics(x_api_key: str = Header(...)):

    verify_api_key(x_api_key)

    db: Session = SessionLocal()
    searches = db.query(Search).all()

    total_searches = len(searches)
    usernames = [s.searched_username for s in searches]
    unique_users = len(set(usernames))
    top_5 = Counter(usernames).most_common(5)

    searches_per_day = {}

    for s in searches:
        day = s.timestamp.date().isoformat()
        searches_per_day[day] = searches_per_day.get(day, 0) + 1

    db.close()

    return {
        "total_searches": total_searches,
        "unique_usernames_searched": unique_users,
        "top_5_usernames": top_5,
        "searches_per_day": searches_per_day
    }

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 10000))
    uvicorn.run("server:app", host="0.0.0.0", port=port)