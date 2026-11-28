import sys
import os

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ai_assistant import SessionMemory, stream_chat, detect_backend

backend, model, url = detect_backend()
print(f"Detected Backend: {backend} | Model: {model} | URL: {url}")

print("\n--- Test 1: Guardrail (Off-topic refusal) ---")
mem1 = SessionMemory()
mem1.add_user("write a romantic story about two robots in Paris")
reply1 = "".join(stream_chat(mem1.build_messages()))
print("Response:", reply1)

print("\n--- Test 2: RAG-Augmented Error Diagnosis (Python 3.13 cgi removal) ---")
mem2 = SessionMemory()
mem2.record_action(
    cmd="python script.py",
    output="ModuleNotFoundError: No module named 'cgi'",
    status=1,
    cwd="C:/Projects/WebApp",
)
mem2.add_user(
    "A command just ran in the terminal.\n"
    "Directory: C:/Projects/WebApp\n"
    "Exit status: 1\n"
    "Command: python script.py\n"
    "Output:\nModuleNotFoundError: No module named 'cgi'"
)
reply2 = "".join(stream_chat(mem2.build_messages()))
print("Response:\n", reply2)

print("\n--- Test 3: RAG with exit status 0 (import cgi success in Python 3.11) ---")
mem3 = SessionMemory()
mem3.record_action(
    cmd='python -c "import cgi"',
    output="(no output)",
    status=0,
    cwd="C:/Projects/WebApp",
)
mem3.add_user(
    "A command just ran in the terminal.\n"
    "Directory: C:/Projects/WebApp\n"
    "Exit status: 0\n"
    "Command: python -c \"import cgi\"\n"
    "Output:\n(no output)"
)
reply3 = "".join(stream_chat(mem3.build_messages()))
print("Response:\n", reply3)
