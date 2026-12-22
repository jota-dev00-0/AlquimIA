"""Single-user Google OAuth; credentials are encrypted before persistence."""
import base64
import hashlib
import json
import os
import secrets
import time
from urllib.parse import urlencode
from . import action_repository as repo

SCOPES='openid email https://www.googleapis.com/auth/calendar.events'

class IntegrationError(Exception):
    def __init__(self, code):
        self.code=code
        super().__init__(code)

def cipher():
    from cryptography.fernet import Fernet
    try:
        return Fernet(os.environ['TOKEN_ENCRYPTION_KEY'].encode())
    except (KeyError, ValueError):
        raise IntegrationError('not_configured') from None

def credentials():
    names=('GOOGLE_CLIENT_ID','GOOGLE_CLIENT_SECRET','GOOGLE_REDIRECT_URI')
    if any(not os.getenv(k) for k in names):
        raise IntegrationError('not_configured')
    return {k:os.environ[k] for k in names}

async def authorization_url():
    c=credentials()
    enc=cipher()
    nonce=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(64)
    state=enc.encrypt(json.dumps({'nonce':nonce,'verifier':verifier}).encode()).decode()
    await repo.query("delete from oauth_states where expires_at < now()")
    await repo.query("insert into oauth_states(nonce,expires_at) values(%s,now()+interval '10 minutes')",(nonce,))
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=').decode()
    return 'https://accounts.google.com/o/oauth2/v2/auth?'+urlencode({
        'client_id':c['GOOGLE_CLIENT_ID'],'redirect_uri':c['GOOGLE_REDIRECT_URI'],
        'response_type':'code','scope':SCOPES,'access_type':'offline','prompt':'consent',
        'state':state,'code_challenge':challenge,'code_challenge_method':'S256'})

async def consume_state(state):
    from cryptography.fernet import InvalidToken
    try:
        data=json.loads(cipher().decrypt(state.encode(),ttl=600))
        nonce=data['nonce']
        verifier=data['verifier']
    except (InvalidToken, ValueError, KeyError, TypeError):
        raise IntegrationError('oauth_invalid_state') from None
    row=await repo.query('delete from oauth_states where nonce=%s and expires_at>now() returning nonce',(nonce,))
    if not row:
        raise IntegrationError('oauth_invalid_state')
    return verifier

async def token_request(data):
    import httpx
    c=credentials()
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.post('https://oauth2.googleapis.com/token',data={
            **data,'client_id':c['GOOGLE_CLIENT_ID'],'client_secret':c['GOOGLE_CLIENT_SECRET']})
    if response.status_code==400 and response.json().get('error')=='invalid_grant':
        raise IntegrationError('google_auth_expired')
    if response.status_code!=200:
        raise IntegrationError('google_unavailable')
    return response.json()

async def save_tokens(tokens,email):
    encrypted=cipher().encrypt(json.dumps(tokens).encode()).decode()
    await repo.query('insert into google_connection(id,email,tokens) values(1,%s,%s) on conflict(id) do update set email=excluded.email,tokens=excluded.tokens,updated_at=now()', (email,encrypted))

async def exchange(code,state):
    import httpx
    verifier=await consume_state(state)
    c=credentials()
    tokens=await token_request({'code':code,'grant_type':'authorization_code',
        'redirect_uri':c['GOOGLE_REDIRECT_URI'],'code_verifier':verifier})
    granted=set(tokens.get('scope','').split())
    if 'https://www.googleapis.com/auth/userinfo.email' in granted:
        granted.add('email')
    if not set(SCOPES.split()).issubset(granted) or not tokens.get('refresh_token'):
        raise IntegrationError('google_missing_scope')
    async with httpx.AsyncClient(timeout=20) as client:
        response=await client.get('https://openidconnect.googleapis.com/v1/userinfo',headers={'Authorization':'Bearer '+tokens['access_token']})
    if response.status_code!=200 or not response.json().get('email_verified'):
        raise IntegrationError('google_auth_expired')
    tokens['expires_at']=time.time()+tokens.get('expires_in',3600)
    tokens.pop('id_token',None)
    await save_tokens(tokens,response.json()['email'])

async def access_token():
    from cryptography.fernet import InvalidToken
    row=await repo.query('select email,tokens from google_connection where id=1')
    if not row:
        raise IntegrationError('google_not_connected')
    try:
        tokens=json.loads(cipher().decrypt(row['tokens'].encode()))
    except (InvalidToken, ValueError):
        raise IntegrationError('google_auth_expired') from None
    if tokens.get('expires_at',0)<time.time()+60:
        refreshed=await token_request({'grant_type':'refresh_token','refresh_token':tokens['refresh_token']})
        tokens.update(refreshed)
        tokens['expires_at']=time.time()+refreshed.get('expires_in',3600)
        tokens.pop('id_token',None)
        await save_tokens(tokens,row['email'])
    return tokens['access_token'],row['email']

async def status():
    try:
        _,email=await access_token()
        return {'status':'connected','email':email}
    except IntegrationError as exc:
        return {'status': {'google_not_connected':'disconnected','google_auth_expired':'expired'}.get(exc.code,'unavailable'), 'code':exc.code}
