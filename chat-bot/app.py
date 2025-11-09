# app.py
import os
from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File
from fastapi.responses import HTMLResponse, JSONResponse
import pinecone
from fpdf import FPDF
import traceback

# --- Load .env ---
load_dotenv()

GROQ_API_KEY = os.getenv("GROQ_API_KEY")
PINECONE_API_KEY = os.getenv("PINECONE_API_KEY")
PINECONE_ENV = os.getenv("PINECONE_ENV")
PINECONE_INDEX = os.getenv("PINECONE_INDEX", "chatbox")

if not PINECONE_API_KEY or not PINECONE_ENV:
    raise RuntimeError("Missing Pinecone API keys in .env")

# --- Pinecone init ---
pinecone.init(
    api_key=PINECONE_API_KEY,
    environment=PINECONE_ENV
)

# ✅ FIXED — remove .names()
if PINECONE_INDEX not in pinecone.list_indexes():
    pinecone.create_index(PINECONE_INDEX, dimension=1024, metric="cosine")

index = pinecone.Index(PINECONE_INDEX)

app = FastAPI(title="Chatbot + Pinecone + PDF")

# UI
@app.get("/", response_class=HTMLResponse)
async def home():
    return """
    <html>
    <body style="font-family: Arial; margin: 40px;">
      <h2>Chatbot with File Upload (Groq + Pinecone)</h2>
      <input type="file" id="fileInput" accept=".txt">
      <button onclick="uploadFile()">Upload</button>
      <p id="status"></p>
      <textarea id="question" placeholder="Ask a question..." style="width:100%;height:100px;"></textarea>
      <button onclick="askQuestion()">Ask</button>
      <p id="answer"></p>
      <script>
        async function uploadFile() {
          const fi = document.getElementById('fileInput');
          if (!fi.files.length) return alert("Choose a file!");
          const fd = new FormData();
          fd.append('file', fi.files[0]);
          const res = await fetch('/upload', { method: 'POST', body: fd });
          const data = await res.json();
          document.getElementById('status').innerText = data.message;
        }
        async function askQuestion() {
          const q = document.getElementById('question').value;
          const res = await fetch('/chat', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ message: q })
          });
          const data = await res.json();
          document.getElementById('answer').innerText = data.reply || data.error;
        }
      </script>
    </body>
    </html>
    """

# upload
@app.post("/upload")
async def upload(file: UploadFile = File(...)):
    try:
        content = await file.read()
        text = content.decode("utf-8", errors="ignore")
        with open("data.txt", "w", encoding="utf-8") as f:
            f.write(text)
        return JSONResponse({"message": f"File '{file.filename}' uploaded successfully"})
    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)

# chat
@app.post("/chat")
async def chat(payload: dict):
    try:
        message = payload.get("message", "").strip()
        if not message:
            return JSONResponse({"error": "Empty message"}, status_code=400)

        context = ""
        if os.path.exists("data.txt"):
            with open("data.txt", "r", encoding="utf-8") as f:
                context = f.read()

        combined_prompt = f"Context:\n{context}\n\nQuestion:\n{message}"

        # dummy store
        index.upsert(vectors=[("q1", [0.0] * 1024, {"text": combined_prompt})])

        reply = f"Received your question: {message}\n\nContext preview:\n{context[:200]}..."

        pdf = FPDF()
        pdf.add_page()
        pdf.set_font("Arial", size=12)
        pdf.multi_cell(0, 8, f"Question: {message}\n\nReply: {reply}")
        pdf.output("reply.pdf")

        return JSONResponse({"reply": reply, "pdf": "reply.pdf"})

    except Exception as e:
        traceback.print_exc()
        return JSONResponse({"error": str(e)}, status_code=500)