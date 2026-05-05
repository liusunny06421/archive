# How to Run Movie Import with TMDB API Key

## Step 1: Get a TMDB API Key

1. **Create a free account** at https://www.themoviedb.org/
   - Click "Sign Up" in the top right
   - Verify your email

2. **Get your API key**:
   - Go to https://www.themoviedb.org/settings/api
   - Click "Request an API Key"
   - Select "Developer" (for personal use)
   - Fill out the application form:
     - Application Name: "Movie Beli" (or any name)
     - Application URL: http://localhost:8000 (or your URL)
     - Application Summary: "Personal movie ranking app"
   - Accept the terms and submit
   - Copy your **API Key (v3 auth)** - it looks like: `abc123def456ghi789jkl012mno345pq`

## Step 2: Configure the API Key

You have **two options** to set the API key:

### Option A: Using .env file (Recommended)

1. Create a `.env` file in the `backend` directory:
```bash
cd backend
touch .env
```

2. Add your API key to the `.env` file:
```bash
DATABASE_URL=sqlite:///./moviegenerator.db
SECRET_KEY=dev-secret-key-change-in-production-12345
ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=30
TMDB_API_KEY=your-actual-api-key-here
```

Replace `your-actual-api-key-here` with your actual TMDB API key.

### Option B: Directly in config.py (Quick test)

Edit `backend/app/config.py` and change:
```python
tmdb_api_key: str = "your-tmdb-api-key-here"
```
to:
```python
tmdb_api_key: str = "your-actual-api-key-here"
```

## Step 3: Run the Import Script

Once your API key is configured:

```bash
cd backend
source venv/bin/activate

# Import ~1000 movies (50 pages)
python scripts/import_movies.py --pages 50

# Or start with a smaller test (10 pages = ~200 movies)
python scripts/import_movies.py --pages 10
```

## Example Output

```
============================================================
Movie Import Script
============================================================
Fetching 50 pages starting from page 1
Expected movies: ~1000
============================================================

[1/50] Fetching page 1... Found 20 movies ✅ Imported: 20, Skipped: 0
[2/50] Fetching page 2... Found 20 movies ✅ Imported: 20, Skipped: 0
[3/50] Fetching page 3... Found 20 movies ✅ Imported: 20, Skipped: 0
...

============================================================
📊 Import Summary
============================================================
Total movies fetched: 1000
✅ Movies imported: 1000
⏭️  Movies skipped (already exist): 0
============================================================
```

## Troubleshooting

### "TMDB API key not configured" warning
- Make sure your `.env` file is in the `backend` directory
- Check that `TMDB_API_KEY=your-key` is in the `.env` file (no quotes around the key)
- Restart the script after creating/editing `.env`

### API rate limit errors
- TMDB allows 40 requests per 10 seconds
- The script automatically adds delays between requests
- If you see rate limit errors, wait a few minutes and try again

### "Module not found" errors
- Make sure you're in the `backend` directory
- Make sure the virtual environment is activated: `source venv/bin/activate`

## Quick Test

Test with a small import first:
```bash
python scripts/import_movies.py --pages 2 --dry-run
```

This will test the connection without saving anything to the database.

