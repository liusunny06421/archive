# Movie Beli App

A social movie ranking and recommendation app inspired by Beli's restaurant ranking system.

## Features

- Rate and review movies
- Connect with friends and see their ratings
- Personalized movie recommendations using collaborative filtering
- Dual scoring system (personal + friends' preferences)
- Watchlist management
- Movie discovery and search

## Tech Stack

- **Backend**: FastAPI (Python)
- **Frontend**: React with TypeScript
- **Database**: PostgreSQL
- **Movie Data**: TMDB API

## Setup

### Backend Setup

1. Create virtual environment:
```bash
cd backend
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
```

2. Install dependencies:
```bash
pip install -r requirements.txt
```

3. Set up environment variables:
```bash
cp .env.example .env
# Edit .env with your database and API keys
```

4. Run database migrations:
```bash
alembic upgrade head
```

5. Start the server:
```bash
uvicorn app.main:app --reload
```

### Frontend Setup

1. Install dependencies:
```bash
cd frontend
npm install
```

2. Start the development server:
```bash
npm start
```

## Environment Variables

- `DATABASE_URL`: PostgreSQL connection string (or SQLite for local dev)
- `SECRET_KEY`: JWT secret key
- `TMDB_API_KEY`: The Movie Database API key
- `ALGORITHM`: JWT algorithm (default: HS256)
- `ACCESS_TOKEN_EXPIRE_MINUTES`: Token expiration time

## Bulk Movie Import

To efficiently populate the database with movies from TMDB:

```bash
cd backend
source venv/bin/activate
python scripts/import_movies.py --pages 50
```

This will import approximately 1000 popular movies (50 pages × 20 movies/page).

### Import Options

- `--pages`: Number of pages to fetch (default: 50)
- `--start-page`: Starting page number (default: 1)
- `--dry-run`: Test run without saving to database

### Examples

```bash
# Import 1000 movies (50 pages)
python scripts/import_movies.py --pages 50

# Import 2000 movies (100 pages)
python scripts/import_movies.py --pages 100

# Test import without saving
python scripts/import_movies.py --pages 10 --dry-run

# Import specific page range
python scripts/import_movies.py --pages 20 --start-page 10
```

**Note**: Make sure you have a valid TMDB API key configured. Get a free API key from https://www.themoviedb.org/

