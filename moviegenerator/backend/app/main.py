from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api import auth, movies, ratings, friends, recommendations, watchlist, admin, pairwise, users, excluded_recommendations
from app.database import engine, Base
from app.config import settings

# Create tables
Base.metadata.create_all(bind=engine)

app = FastAPI(title="Movie Beli API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router, prefix="/api/auth", tags=["auth"])
app.include_router(movies.router, prefix="/api/movies", tags=["movies"])
app.include_router(ratings.router, prefix="/api/ratings", tags=["ratings"])
app.include_router(friends.router, prefix="/api/friends", tags=["friends"])
app.include_router(recommendations.router, prefix="/api/recommendations", tags=["recommendations"])
app.include_router(watchlist.router, prefix="/api/watchlist", tags=["watchlist"])
app.include_router(admin.router, prefix="/api/admin", tags=["admin"])
app.include_router(pairwise.router, prefix="/api/pairwise", tags=["pairwise"])
app.include_router(users.router, prefix="/api/users", tags=["users"])
app.include_router(excluded_recommendations.router, prefix="/api/excluded-recommendations", tags=["excluded-recommendations"])


@app.get("/")
def root():
    return {"message": "Movie Beli API"}


@app.get("/health")
def health():
    return {"status": "healthy"}

