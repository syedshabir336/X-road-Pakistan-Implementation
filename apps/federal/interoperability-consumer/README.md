# Federal X-Road interoperability consumer

Standalone consumer gateway for calling configured X-Road services. It contains no provider database and owns only its outbound Security Server client configuration.

## Run and test

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
python -m pytest -q
```

## Configuration

- `XROAD_CLIENT_ID`: registered consumer member/subsystem identity.
- `XROAD_NADRA_VERIFY_URL`: X-Road client-proxy service URL for synthetic identity verification.
- `XROAD_BALOCHISTAN_OFFICES_URL`: X-Road client-proxy service URL for the synthetic Balochistan office directory.
- `XROAD_CA_BUNDLE`: optional CA bundle path. TLS verification remains enabled; redirects and ambient proxy environment settings are disabled by the client.

The service never stores provider data or shares a database with federal or provincial providers. X-Road member identity and service access rights must be configured independently in the relevant trust domain. This is a local proof of concept, not an authorised government gateway.
