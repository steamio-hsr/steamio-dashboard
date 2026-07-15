#!/bin/bash

mkdir -p .streamlit

cat > .streamlit/secrets.toml << EOF
[connections.postgresql]
url = "postgresql+psycopg2://${PGUSER}:${PGPASSWORD}@${PGHOST}:${PGPORT:-5432}/${PGDATABASE}?sslmode=require"
EOF

python email_scheduler.py >> /tmp/email_scheduler.log 2>&1 &
echo "Email scheduler started (PID $!)"

streamlit run app.py
