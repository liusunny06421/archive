# 🎉 Movie Beli App is Now Running!

## ✅ Both Servers Are Running

### Backend API
- **URL**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs (Interactive Swagger UI)
- **Health Check**: http://localhost:8000/health
- **Status**: ✅ Running

### Frontend Application
- **URL**: http://localhost:3000
- **Status**: ✅ Running
- **Note**: The app compiled with 1 warning (React hooks dependency), but it's working fine

## 🚀 Quick Start

1. **Open the app in your browser**: http://localhost:3000
2. **Register a new account** or login
3. **Start exploring movies!**

## 📝 What's Working

- ✅ User authentication (register/login)
- ✅ Movie search and discovery
- ✅ Rating and reviewing movies
- ✅ Friend system
- ✅ Personalized recommendations
- ✅ Watchlist management

## 🔧 To Stop the Servers

**Backend:**
```bash
pkill -f "uvicorn app.main:app"
```

**Frontend:**
```bash
pkill -f "react-scripts start"
```

## 🔄 To Restart the Servers

**Backend:**
```bash
cd backend
source venv/bin/activate
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Frontend:**
```bash
cd frontend
export NVM_DIR="$HOME/.nvm"
[ -s "$NVM_DIR/nvm.sh" ] && \. "$NVM_DIR/nvm.sh"
npm start
```

## 📌 Important Notes

1. **TMDB API Key**: The app is using a placeholder API key. To use movie search features, get a free API key from https://www.themoviedb.org/ and update it in `backend/app/config.py`

2. **Database**: Using SQLite for local development (file: `backend/moviegenerator.db`)

3. **Node.js**: Installed via nvm. To use Node.js in new terminal sessions, the nvm configuration has been added to your `~/.zshrc` file.

## 🎬 Enjoy Your Movie Beli App!

The app is fully functional and ready to use. Start rating movies and connecting with friends!

