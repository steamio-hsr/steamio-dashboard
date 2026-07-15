#!/bin/bash

mkdir -p .streamlit

cat > .streamlit/secrets.toml << EOF
[connections.postgresql]
dialect = "postgresql"
host = "${PGHOST}"
port = ${PGPORT:-5432}
database = "${PGDATABASE}"
username = "${PGUSER}"
password = "${PGPASSWORD}"
EOF

python email_scheduler.py >> /tmp/email_scheduler.log 2>&1 &
echo "Email scheduler started (PID $!)"

streamlit run app.py
