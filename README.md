# Study Buddy

A small FastAPI web app that helps users save study materials and auto-generate quizzes using the Groq API.

Minimal, focused, and easy to run locally.

## Features
- User signup/login with secure password hashing
- Save study materials
- Generate multiple-choice quizzes from study material (via Groq)
- Track quiz results and progress

## Quick start
1. Create a virtual environment (recommended) and install dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

2. Configure environment variables. Create a `.env` file in the project root (or set these in your environment):

```
MONGODB_URL=mongodb://localhost:27017/
GROQ_API_KEY=your_groq_api_key_here
SECRET_KEY=some_long_random_secret
```

3. Run the app:

```powershell
python main.py
```

Open http://localhost:8000 in your browser.

## API endpoints (important)
- GET / — Login page
- GET /signup — Signup page
- POST /api/signup — Create a new user (form fields: `username`, `password`)
- POST /api/login — Login (form fields: `username`, `password`)
- POST /api/generate-quiz/{material_id} — Generate quiz for a material

## Notes on password hashing
This project uses passlib's `bcrypt_sha256` as the primary hashing scheme (with `bcrypt` as a fallback). This avoids the native bcrypt 72-byte input limit by first hashing the password with SHA-256. This keeps stored passwords secure while avoiding errors for long inputs.

If you prefer Argon2 instead, change the `CryptContext` configuration in `main.py` and add `argon2-cffi` to `requirements.txt`.

## Tests
A basic test file `test_quiz_generation.py` exists. Run tests with pytest if installed:

```powershell
python -m pip install pytest
pytest -q
```

## Troubleshooting
- If you see errors from `passlib` about password length, ensure the app is using `bcrypt_sha256` in `main.py`.
- If Groq requests fail, verify `GROQ_API_KEY` and network connectivity.
- If `httpx` or `groq` SDK errors appear, check versions pinned in `requirements.txt`.

## License
Mohammad Sofyan Abdullah - Faiq Ahmed
