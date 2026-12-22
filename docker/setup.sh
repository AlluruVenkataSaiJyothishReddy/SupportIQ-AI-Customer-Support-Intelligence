#!/bin/sh
# Writes .env in the project's main folder (next to compose.yaml) with new random secrets. Never changes an existing file.
set -eu
cd "$(dirname "$0")/.."
if [ -e .env ]; then
    echo ".env already exists, so nothing was changed."
    exit 0
fi
umask 077
secret() { openssl rand -hex 32; }
cat > .env <<EOF
# Read by Docker Compose. Never commit or share this file.
POSTGRES_PASSWORD=$(secret)
APP_DB_PASSWORD=$(secret)
JWT_SECRET=$(secret)
APPROVAL_SIGNING_KEY=$(secret)

# Groq key for the chatbot and AI suggestions. Everything else works without it.
LLM_API_KEY=

# http://localhost:8080, reachable from this computer only.
HTTP_PORT=127.0.0.1:8080
COOKIE_SECURE=false

# Only for compose.https.yaml: the domain name that points to this server.
DOMAIN=
EOF
echo "Created .env with new secrets."
