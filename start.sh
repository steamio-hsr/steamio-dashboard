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

streamlit run app.py
