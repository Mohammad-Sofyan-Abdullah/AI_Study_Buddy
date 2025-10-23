from fastapi import FastAPI, Request, Form, HTTPException, Depends
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pymongo import MongoClient
from bson import ObjectId
from datetime import datetime, timedelta
from passlib.context import CryptContext
from jose import JWTError, jwt
import os
from dotenv import load_dotenv
from groq import Groq
import json

load_dotenv()

app = FastAPI()

# Configuration - use environment variables or defaults
MONGODB_URL = os.getenv("MONGODB_URL", "Add Your MongoDB URL Here")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "Add Your GROQ API Key Here")
SECRET_KEY = os.getenv("SECRET_KEY", "Add Your Secret Key Here")

# MongoDB setup
client = MongoClient(MONGODB_URL)
db = client.study_buddy

# Groq setup
groq_client = Groq(api_key=GROQ_API_KEY)

# Security
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
ALGORITHM = "HS256"

# Templates
templates = Jinja2Templates(directory="templates")
app.mount("/static", StaticFiles(directory="static"), name="static")


def get_password_hash(password):
    return pwd_context.hash(password)


def verify_password(plain_password, hashed_password):
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(days=7)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def get_current_user(request: Request):
    token = request.cookies.get("access_token")
    if not token:
        return None
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username = payload.get("sub")
        if username is None:
            return None
        user = db.users.find_one({"username": username})
        return user
    except JWTError:
        return None


@app.get("/", response_class=HTMLResponse)
async def home(request: Request):
    user = get_current_user(request)
    if user:
        return RedirectResponse(url="/dashboard", status_code=302)
    return templates.TemplateResponse("login.html", {"request": request})


@app.get("/signup", response_class=HTMLResponse)
async def signup_page(request: Request):
    return templates.TemplateResponse("signup.html", {"request": request})


@app.post("/api/signup")
async def signup(username: str = Form(...), password: str = Form(...)):
    if db.users.find_one({"username": username}):
        raise HTTPException(status_code=400, detail="Username already exists")
    
    hashed_password = get_password_hash(password)
    db.users.insert_one({
        "username": username,
        "password": hashed_password,
        "created_at": datetime.utcnow()
    })
    return {"message": "User created successfully"}


@app.post("/api/login")
async def login(username: str = Form(...), password: str = Form(...)):
    user = db.users.find_one({"username": username})
    if not user or not verify_password(password, user["password"]):
        raise HTTPException(status_code=400, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": username})
    response = JSONResponse(content={"message": "Login successful"})
    response.set_cookie(key="access_token", value=access_token, httponly=True)
    return response


@app.get("/api/logout")
async def logout():
    response = RedirectResponse(url="/", status_code=302)
    response.delete_cookie("access_token")
    return response


@app.get("/dashboard", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=302)
    
    materials = list(db.materials.find({"user_id": str(user["_id"])}).sort("created_at", -1))
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "username": user["username"],
        "materials": materials
    })


@app.post("/api/materials")
async def create_material(request: Request, title: str = Form(...), content: str = Form(...)):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    material_id = db.materials.insert_one({
        "user_id": str(user["_id"]),
        "title": title,
        "content": content,
        "created_at": datetime.utcnow()
    }).inserted_id
    
    return {"message": "Material created", "id": str(material_id)}


@app.get("/quiz/{material_id}", response_class=HTMLResponse)
async def quiz_page(request: Request, material_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=302)
    
    material = db.materials.find_one({"_id": ObjectId(material_id), "user_id": str(user["_id"])})
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")
    
    return templates.TemplateResponse("quiz.html", {
        "request": request,
        "material": material,
        "material_id": material_id
    })


@app.post("/api/generate-quiz/{material_id}")
async def generate_quiz(request: Request, material_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    material = db.materials.find_one({"_id": ObjectId(material_id), "user_id": str(user["_id"])})
    if not material:
        raise HTTPException(status_code=404, detail="Material not found")
    
    # Generate quiz using Groq
    prompt = f"""Based on the following study material, generate 5 multiple choice questions to test understanding.

Study Material:
{material['content']}

Return ONLY a valid JSON array with this exact format, no other text:
[
  {{
    "question": "Question text here?",
    "options": ["Option A", "Option B", "Option C", "Option D"],
    "correct": 0,
    "explanation": "Brief explanation why this answer is correct"
  }}
]

Make sure questions test real understanding, not just memorization."""

    try:
        print(f"Generating quiz for material: {material_id}")
        print(f"Content length: {len(material['content'])} characters")
        
        chat_completion = groq_client.chat.completions.create(
            messages=[
                {
                    "role": "system",
                    "content": "You are a helpful study assistant that creates quiz questions. Always respond with valid JSON only."
                },
                {
                    "role": "user",
                    "content": prompt
                }
            ],
            model="openai/gpt-oss-20b",  # Updated to current model
            temperature=0.7,
            max_tokens=2000
        )
        
        response_text = chat_completion.choices[0].message.content.strip()
        print(f"AI Response: {response_text[:200]}...")
        
        # Extract JSON from response
        start_idx = response_text.find('[')
        end_idx = response_text.rfind(']') + 1
        if start_idx != -1 and end_idx != 0:
            response_text = response_text[start_idx:end_idx]
        
        questions = json.loads(response_text)
        print(f"Successfully parsed {len(questions)} questions")
        
        # Save quiz to database
        quiz_id = db.quizzes.insert_one({
            "material_id": material_id,
            "user_id": str(user["_id"]),
            "questions": questions,
            "created_at": datetime.utcnow()
        }).inserted_id
        
        return {"questions": questions, "quiz_id": str(quiz_id)}
    
    except json.JSONDecodeError as e:
        print(f"JSON Parse Error: {str(e)}")
        print(f"Response was: {response_text}")
        raise HTTPException(status_code=500, detail=f"Failed to parse AI response: {str(e)}")
    except Exception as e:
        print(f"Error generating quiz: {str(e)}")
        import traceback
        traceback.print_exc()
        raise HTTPException(status_code=500, detail=f"Error generating quiz: {str(e)}")


@app.post("/api/submit-quiz/{quiz_id}")
async def submit_quiz(request: Request, quiz_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401, detail="Not authenticated")
    
    data = await request.json()
    answers = data.get("answers", [])
    
    quiz = db.quizzes.find_one({"_id": ObjectId(quiz_id), "user_id": str(user["_id"])})
    if not quiz:
        raise HTTPException(status_code=404, detail="Quiz not found")
    
    # Calculate score
    correct = 0
    total = len(quiz["questions"])
    
    for i, answer in enumerate(answers):
        if i < total and answer == quiz["questions"][i]["correct"]:
            correct += 1
    
    score = (correct / total) * 100 if total > 0 else 0
    
    # Save result
    db.results.insert_one({
        "user_id": str(user["_id"]),
        "quiz_id": quiz_id,
        "material_id": quiz["material_id"],
        "score": score,
        "correct": correct,
        "total": total,
        "answers": answers,
        "created_at": datetime.utcnow()
    })
    
    return {"score": score, "correct": correct, "total": total}


@app.get("/progress", response_class=HTMLResponse)
async def progress_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/", status_code=302)
    
    results = list(db.results.find({"user_id": str(user["_id"])}).sort("created_at", -1).limit(10))
    
    # Get material titles
    for result in results:
        material = db.materials.find_one({"_id": ObjectId(result["material_id"])})
        result["material_title"] = material["title"] if material else "Unknown"
    
    return templates.TemplateResponse("progress.html", {
        "request": request,
        "username": user["username"],
        "results": results
    })


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)

