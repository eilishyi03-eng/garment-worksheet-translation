import os, hmac, time, threading
from collections import deque
from flask import Flask, request, jsonify, send_from_directory
import requests
app=Flask(__name__)
app.config['MAX_CONTENT_LENGTH']=100_000
lock=threading.Lock(); calls=deque()
@app.get('/')
def home(): return send_from_directory(app.root_path,'index.html')
@app.post('/api/translate')
def translate():
    secret=os.getenv('APP_ACCESS_CODE',''); key=os.getenv('OPENAI_API_KEY','')
    if not secret or not key: return jsonify(error={'message':'Server not configured'}),503
    if not hmac.compare_digest(request.headers.get('X-Access-Code','').encode(),secret.encode()): return jsonify(error={'message':'Invalid access code'}),403
    data=request.get_json(silent=True)
    if not isinstance(data,dict): return jsonify(error={'message':'Invalid request'}),400
    messages=data.get('messages')
    if not isinstance(messages,list) or len(messages)!=2 or any(not isinstance(m,dict) or not isinstance(m.get('content'),str) for m in messages): return jsonify(error={'message':'Invalid messages'}),400
    if sum(len(m['content']) for m in messages)>30000: return jsonify(error={'message':'Batch too large'}),400
    with lock:
        now=time.monotonic()
        while calls and now-calls[0]>86400: calls.popleft()
        if len(calls)>=100 or sum(now-t<60 for t in calls)>=10: return jsonify(error={'message':'Usage limit reached; try later'}),429
        calls.append(now)
    try:
        r=requests.post('https://api.openai.com/v1/chat/completions',headers={'Authorization':'Bearer '+key},json={'model':'gpt-4.1-mini','messages':[{'role':role,'content':m['content']} for role,m in zip(['system','user'],messages)],'response_format':{'type':'json_object'},'max_completion_tokens':6000},timeout=90)
        if not r.ok: return jsonify(error={'message':f'OpenAI request failed ({r.status_code})'}),502
        return jsonify(r.json())
    except requests.RequestException: return jsonify(error={'message':'Translation service unavailable'}),502
