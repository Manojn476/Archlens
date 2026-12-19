"""Technology knowledge base: package names and file markers mapped to technologies.

Pure lookup data, used to detect the stack from manifests (package.json,
requirements.txt, go.mod, pom.xml ...), from imports, and from marker files.
"""
import json
import os
import re

_TABLE = """
react|React|Frontend
react-dom|React|Frontend
next|Next.js|Frontend
vue|Vue|Frontend
nuxt|Nuxt|Frontend
svelte|Svelte|Frontend
@sveltejs/kit|SvelteKit|Frontend
@angular/core|Angular|Frontend
solid-js|SolidJS|Frontend
preact|Preact|Frontend
redux|Redux|Frontend
@reduxjs/toolkit|Redux Toolkit|Frontend
zustand|Zustand|Frontend
pinia|Pinia|Frontend
vuex|Vuex|Frontend
react-router|React Router|Frontend
react-router-dom|React Router|Frontend
@tanstack/react-query|TanStack Query|Frontend
tailwindcss|Tailwind CSS|Frontend
styled-components|styled-components|Frontend
@mui/material|Material UI|Frontend
@chakra-ui/react|Chakra UI|Frontend
axios|Axios|Frontend
three|three.js|Frontend
d3|D3|Frontend
chart.js|Chart.js|Frontend
express|Express|Backend
fastify|Fastify|Backend
koa|Koa|Backend
@nestjs/core|NestJS|Backend
@hapi/hapi|hapi|Backend
graphql|GraphQL|Backend
apollo-server|Apollo Server|Backend
@apollo/server|Apollo Server|Backend
socket.io|Socket.IO|Backend
trpc|tRPC|Backend
@trpc/server|tRPC|Backend
flask|Flask|Backend
django|Django|Backend
djangorestframework|Django REST|Backend
rest_framework|Django REST|Backend
fastapi|FastAPI|Backend
starlette|Starlette|Backend
uvicorn|Uvicorn|Backend
gunicorn|Gunicorn|Backend
aiohttp|aiohttp|Backend
tornado|Tornado|Backend
pydantic|Pydantic|Backend
requests|Requests|Backend
httpx|HTTPX|Backend
github.com/gin-gonic/gin|Gin|Backend
github.com/labstack/echo|Echo|Backend
github.com/gofiber/fiber|Fiber|Backend
github.com/gorilla/mux|Gorilla Mux|Backend
github.com/go-chi/chi|chi|Backend
spring-boot-starter-web|Spring Boot|Backend
org.springframework|Spring|Backend
rails|Ruby on Rails|Backend
sinatra|Sinatra|Backend
laravel/framework|Laravel|Backend
illuminate|Laravel|Backend
symfony|Symfony|Backend
actix-web|Actix Web|Backend
axum|Axum|Backend
rocket|Rocket|Backend
tokio|Tokio|Backend
serde|Serde|Backend
sqlalchemy|SQLAlchemy|Data
flask_sqlalchemy|SQLAlchemy|Data
flask-sqlalchemy|SQLAlchemy|Data
alembic|Alembic|Data
psycopg2|PostgreSQL|Data
psycopg2-binary|PostgreSQL|Data
psycopg|PostgreSQL|Data
asyncpg|PostgreSQL|Data
pg|PostgreSQL|Data
mysql|MySQL|Data
mysql2|MySQL|Data
pymysql|MySQL|Data
better-sqlite3|SQLite|Data
sqlite3|SQLite|Data
pymongo|MongoDB|Data
mongoose|MongoDB|Data
mongodb|MongoDB|Data
motor|MongoDB|Data
redis|Redis|Data
ioredis|Redis|Data
prisma|Prisma|Data
@prisma/client|Prisma|Data
typeorm|TypeORM|Data
@nestjs/typeorm|TypeORM|Data
sequelize|Sequelize|Data
knex|Knex|Data
drizzle-orm|Drizzle|Data
spring-boot-starter-data-jpa|Spring Data JPA|Data
hibernate-core|Hibernate|Data
jakarta.persistence|JPA|Data
javax.persistence|JPA|Data
gorm.io/gorm|GORM|Data
activerecord|ActiveRecord|Data
diesel|Diesel|Data
sqlx|SQLx|Data
elasticsearch|Elasticsearch|Data
peewee|Peewee|Data
tortoise-orm|Tortoise ORM|Data
firebase|Firebase|Cloud
firebase-admin|Firebase|Cloud
@supabase/supabase-js|Supabase|Cloud
supabase|Supabase|Cloud
boto3|AWS SDK|Cloud
aws-sdk|AWS SDK|Cloud
@aws-sdk/client-s3|AWS S3|Cloud
google-cloud-storage|Google Cloud|Cloud
azure-storage-blob|Azure|Cloud
stripe|Stripe|Cloud
celery|Celery|Messaging
kafka-python|Kafka|Messaging
kafkajs|Kafka|Messaging
pika|RabbitMQ|Messaging
amqplib|RabbitMQ|Messaging
bullmq|BullMQ|Messaging
bull|Bull|Messaging
jest|Jest|Testing
vitest|Vitest|Testing
mocha|Mocha|Testing
chai|Chai|Testing
cypress|Cypress|Testing
@playwright/test|Playwright|Testing
playwright|Playwright|Testing
@testing-library/react|Testing Library|Testing
supertest|SuperTest|Testing
pytest|pytest|Testing
junit|JUnit|Testing
org.junit|JUnit|Testing
mockito-core|Mockito|Testing
org.mockito|Mockito|Testing
rspec|RSpec|Testing
github.com/stretchr/testify|Testify|Testing
webpack|webpack|Build
vite|Vite|Build
typescript|TypeScript|Build
@babel/core|Babel|Build
esbuild|esbuild|Build
rollup|Rollup|Build
eslint|ESLint|Build
prettier|Prettier|Build
jsonwebtoken|JWT|Auth
passport|Passport|Auth
bcrypt|bcrypt|Auth
bcryptjs|bcrypt|Auth
pyjwt|JWT|Auth
jwt|JWT|Auth
python-jose|JWT|Auth
jose|JWT|Auth
passlib|Passlib|Auth
next-auth|NextAuth|Auth
spring-boot-starter-security|Spring Security|Auth
numpy|NumPy|ML / Data science
pandas|pandas|ML / Data science
scikit-learn|scikit-learn|ML / Data science
sklearn|scikit-learn|ML / Data science
torch|PyTorch|ML / Data science
tensorflow|TensorFlow|ML / Data science
react-native|React Native|Mobile
expo|Expo|Mobile
streamlit|Streamlit|Frontend
gradio|Gradio|Frontend
dash|Dash|Frontend
@remix-run/react|Remix|Frontend
astro|Astro|Frontend
electron|Electron|Desktop
@tauri-apps/api|Tauri|Desktop
sidekiq|Sidekiq|Messaging
rq|RQ|Messaging
dramatiq|Dramatiq|Messaging
click|Click|CLI
typer|Typer|CLI
commander|Commander|CLI
yargs|yargs|CLI
github.com/spf13/cobra|Cobra|CLI
"""

PACKAGES = {}
for _line in _TABLE.strip().splitlines():
    _k, _name, _cat = _line.split("|")
    PACKAGES[_k.lower()] = (_name, _cat)

# (test on a relative path, technology, category)
MARKERS = [
    (lambda p: os.path.basename(p) == "Dockerfile" or p.endswith(".dockerfile"), "Docker", "Infrastructure"),
    (lambda p: os.path.basename(p) in ("docker-compose.yml", "docker-compose.yaml", "compose.yml", "compose.yaml"), "Docker Compose", "Infrastructure"),
    (lambda p: p.startswith(".github/workflows/"), "GitHub Actions", "Infrastructure"),
    (lambda p: os.path.basename(p) == ".gitlab-ci.yml", "GitLab CI", "Infrastructure"),
    (lambda p: os.path.basename(p) == "Jenkinsfile", "Jenkins", "Infrastructure"),
    (lambda p: p.endswith(".tf"), "Terraform", "Infrastructure"),
    (lambda p: os.path.basename(p) == "Chart.yaml", "Helm", "Infrastructure"),
    (lambda p: ("k8s/" in p or "kubernetes/" in p) and p.endswith((".yml", ".yaml")), "Kubernetes", "Infrastructure"),
    (lambda p: os.path.basename(p) == "serverless.yml", "Serverless", "Infrastructure"),
    (lambda p: os.path.basename(p) == "vercel.json", "Vercel", "Infrastructure"),
    (lambda p: os.path.basename(p) == "netlify.toml", "Netlify", "Infrastructure"),
    (lambda p: os.path.basename(p) == "Procfile", "Heroku", "Infrastructure"),
    (lambda p: os.path.basename(p) == "nginx.conf", "Nginx", "Infrastructure"),
    (lambda p: os.path.basename(p) == "schema.prisma", "Prisma", "Data"),
    (lambda p: os.path.basename(p) == "fly.toml", "Fly.io", "Infrastructure"),
    (lambda p: os.path.basename(p) in ("render.yaml", "render.yml"), "Render", "Infrastructure"),
    (lambda p: os.path.basename(p) == "wrangler.toml", "Cloudflare Workers", "Infrastructure"),
    (lambda p: os.path.basename(p) == "railway.json", "Railway", "Infrastructure"),
    (lambda p: os.path.basename(p) == "pubspec.yaml", "Flutter", "Mobile"),
]

MANIFESTS = {
    "package.json", "requirements.txt", "requirements-dev.txt", "pyproject.toml", "Pipfile", "go.mod",
    "pom.xml", "build.gradle", "build.gradle.kts", "Gemfile", "composer.json", "Cargo.toml", "pubspec.yaml",
}

_TOKEN = re.compile(r"[A-Za-z0-9@][A-Za-z0-9@/_\.\-]*")


def lookup(name):
    """Find a technology for a package or import name (exact, then dotted / slashed prefixes)."""
    name = name.lower().strip()
    if name in PACKAGES:
        return PACKAGES[name]
    for sep in (".", "/"):
        parts = name.split(sep)
        for i in range(len(parts) - 1, 0, -1):
            cand = sep.join(parts[:i])
            if cand in PACKAGES:
                return PACKAGES[cand]
    return None


def detect(root, rel_paths_all, externals):
    """rel_paths_all: every file path in the project (not only code). externals: import names."""
    found = {}

    def add(name, cat, source):
        found.setdefault(name, {"name": name, "category": cat, "source": source})

    for rel in rel_paths_all:
        for test, name, cat in MARKERS:
            if test(rel):
                add(name, cat, rel)
        base = os.path.basename(rel)
        if base not in MANIFESTS:
            continue
        try:
            with open(os.path.join(root, rel), encoding="utf-8", errors="ignore") as fh:
                text = fh.read(200_000)
        except OSError:
            continue
        names = []
        if base in ("package.json", "composer.json"):
            try:
                doc = json.loads(text)
                for key in ("dependencies", "devDependencies", "peerDependencies", "require", "require-dev"):
                    names += list((doc.get(key) or {}).keys())
            except ValueError:
                pass
        else:
            names = _TOKEN.findall(text)
        for n in names:
            hit = PACKAGES.get(n.lower()) or (lookup(n) if "." in n or "/" in n else None)
            if hit:
                add(hit[0], hit[1], rel)
    for ext in externals:
        hit = lookup(ext)
        if hit:
            add(hit[0], hit[1], "imports")
    order = ["Frontend", "Backend", "Data", "Auth", "Messaging", "Cloud", "ML / Data science", "Mobile", "Desktop", "CLI", "Testing", "Build", "Infrastructure"]
    return sorted(found.values(), key=lambda t: (order.index(t["category"]) if t["category"] in order else 99, t["name"]))


# ---- system design: runtime resources ---------------------------------------------------
# key|display name|kind   (kind: database, cache, queue, search, storage, edge, external, auth, monitoring, email, ai, payment)
_RESOURCES = """
postgres|PostgreSQL|database
mysql|MySQL|database
mariadb|MariaDB|database
sqlite|SQLite|database
sqlserver|SQL Server|database
oracle|Oracle DB|database
h2|H2 (embedded)|database
sql|SQL database|database
mongodb|MongoDB|database
dynamodb|DynamoDB|database
cassandra|Cassandra|database
neo4j|Neo4j|database
clickhouse|ClickHouse|database
firestore|Cloud Firestore|database
vectordb|Vector database|database
faiss|FAISS vector index|database
redis|Redis|cache
memcached|Memcached|cache
rabbitmq|RabbitMQ|queue
kafka|Kafka|queue
nats|NATS|queue
sqs|Amazon SQS|queue
celery|Celery task queue|queue
bullmq|BullMQ job queue|queue
sidekiq|Sidekiq job queue|queue
rq|RQ job queue|queue
elasticsearch|Elasticsearch|search
meilisearch|Meilisearch|search
typesense|Typesense|search
s3|Amazon S3|storage
gcs|Google Cloud Storage|storage
azureblob|Azure Blob Storage|storage
minio|MinIO|storage
nginx|Nginx|edge
traefik|Traefik|edge
caddy|Caddy|edge
haproxy|HAProxy|edge
envoy|Envoy|edge
ingress|Kubernetes Ingress|edge
apigw|API Gateway|edge
stripe|Stripe|payment
paypal|PayPal|payment
razorpay|Razorpay|payment
twilio|Twilio|external
sendgrid|SendGrid|email
mailgun|Mailgun|email
smtp|SMTP mail server|email
firebase|Firebase|external
supabase|Supabase|external
auth0|Auth0|auth
clerk|Clerk|auth
keycloak|Keycloak|auth
cognito|Amazon Cognito|auth
openai|OpenAI API|ai
anthropic|Anthropic API|ai
gemini|Google Gemini API|ai
huggingface|Hugging Face|ai
googlemaps|Google Maps|external
github|GitHub API|external
slack|Slack|external
cloudinary|Cloudinary|storage
sentry|Sentry|monitoring
datadog|Datadog|monitoring
prometheus|Prometheus|monitoring
grafana|Grafana|monitoring
aws|AWS services|external
"""
RESOURCES = {}
for _line in _RESOURCES.strip().splitlines():
    _k, _name, _kind = _line.split("|")
    RESOURCES[_k] = {"name": _name, "kind": _kind}

# package or import name -> resource key (prefix match on "/" and "." boundaries, like lookup())
_PKG_RES = """
psycopg2 psycopg2-binary psycopg asyncpg pg postgres pg-promise @neondatabase/serverless postgresql tokio-postgres github.com/lib/pq github.com/jackc/pgx gorm.io/driver/postgres org.postgresql|postgres
pymysql mysqlclient mysqldb aiomysql mysql mysql2 mysql-connector-java mysql-connector-j github.com/go-sql-driver/mysql gorm.io/driver/mysql com.mysql|mysql
mariadb|mariadb
better-sqlite3 sqlite3 sqlite sqflite aiosqlite github.com/mattn/go-sqlite3 gorm.io/driver/sqlite|sqlite
pyodbc mssql tedious com.microsoft|sqlserver
cx_oracle oracledb|oracle
h2 com.h2database|h2
sqlalchemy sqlmodel peewee tortoise tortoise-orm prisma @prisma/client typeorm sequelize knex drizzle-orm gorm.io/gorm hibernate-core spring-boot-starter-data-jpa spring-boot-starter-jdbc activerecord diesel sqlx ecto|sql
pymongo motor mongoengine beanie mongodb mongoose mongoid go.mongodb.org/mongo-driver spring-boot-starter-data-mongodb com.mongodb|mongodb
@aws-sdk/client-dynamodb @aws-sdk/lib-dynamodb dynamoose pynamodb|dynamodb
cassandra cassandra-driver|cassandra
neo4j neo4j-driver|neo4j
clickhouse_driver clickhouse-connect @clickhouse/client|clickhouse
cloud_firestore @google-cloud/firestore|firestore
pinecone pinecone-client chromadb qdrant_client weaviate @pinecone-database/pinecone|vectordb
faiss faiss-cpu faiss-gpu|faiss
redis aioredis ioredis @upstash/redis redis-py jedis lettuce-core spring-boot-starter-data-redis github.com/redis/go-redis github.com/go-redis/redis predis/predis django-redis|redis
pymemcache memjs memcache|memcached
pika aio_pika kombu amqplib amqp-connection-manager spring-boot-starter-amqp spring-rabbit github.com/streadway/amqp github.com/rabbitmq/amqp091-go lapin bunny|rabbitmq
kafka confluent_kafka aiokafka kafkajs spring-kafka github.com/segmentio/kafka-go github.com/confluentinc/confluent-kafka-go rdkafka ruby-kafka|kafka
nats nats.py github.com/nats-io/nats.go|nats
@aws-sdk/client-sqs|sqs
celery|celery
bullmq bull bee-queue|bullmq
sidekiq|sidekiq
rq|rq
elasticsearch opensearchpy @elastic/elasticsearch @opensearch-project/opensearch|elasticsearch
meilisearch|meilisearch
typesense|typesense
@aws-sdk/client-s3 aws-sdk/clients/s3 multer-s3|s3
google-cloud-storage @google-cloud/storage|gcs
azure-storage-blob @azure/storage-blob|azureblob
minio|minio
stripe @stripe/stripe-js @stripe/react-stripe-js github.com/stripe/stripe-go|stripe
paypalrestsdk @paypal/checkout-server-sdk @paypal/react-paypal-js|paypal
razorpay|razorpay
twilio|twilio
sendgrid @sendgrid/mail|sendgrid
mailgun mailgun.js|mailgun
nodemailer smtplib aiosmtplib flask_mail flask-mail spring-boot-starter-mail|smtp
firebase firebase-admin firebase_admin firebase_core @react-native-firebase/app|firebase
@supabase/supabase-js supabase supabase_flutter|supabase
auth0 @auth0 @auth0/nextjs-auth0 @auth0/auth0-react @auth0/auth0-spa-js|auth0
@clerk @clerk/nextjs @clerk/clerk-react @clerk/clerk-sdk-node|clerk
python-keycloak keycloak-js|keycloak
amazon-cognito-identity-js|cognito
openai|openai
anthropic @anthropic-ai/sdk|anthropic
google.generativeai google-generativeai @google/generative-ai|gemini
huggingface_hub @huggingface/inference|huggingface
@googlemaps/js-api-loader @react-google-maps/api googlemaps|googlemaps
@octokit/rest octokit pygithub github|github
@slack/web-api slack_sdk slack-sdk|slack
cloudinary|cloudinary
sentry_sdk sentry-sdk @sentry @sentry/node @sentry/react @sentry/nextjs @sentry/browser|sentry
datadog ddtrace dd-trace|datadog
prometheus_client prom-client|prometheus
boto3 botocore aws-sdk github.com/aws/aws-sdk-go github.com/aws/aws-sdk-go-v2|aws
"""
PKG_RESOURCE = {}
for _line in _PKG_RES.strip().splitlines():
    _names, _key = _line.rsplit("|", 1)
    for _n in _names.split():
        PKG_RESOURCE[_n.lower()] = _key


def resource_for(name):
    """Resource key for a package or import name, or None."""
    name = name.lower().strip()
    if name in PKG_RESOURCE:
        return PKG_RESOURCE[name]
    for sep in ("/", "."):
        parts = name.split(sep)
        for i in range(len(parts) - 1, 0, -1):
            cand = sep.join(parts[:i])
            if cand in PKG_RESOURCE:
                return PKG_RESOURCE[cand]
    return None


# connection-string scheme -> resource key (only the scheme is ever read, never credentials)
SCHEMES = {
    "postgres": "postgres", "postgresql": "postgres", "mysql": "mysql", "mariadb": "mariadb", "sqlite": "sqlite",
    "mssql": "sqlserver", "sqlserver": "sqlserver", "oracle": "oracle", "h2": "h2",
    "mongodb": "mongodb", "mongodb+srv": "mongodb", "redis": "redis", "rediss": "redis", "memcached": "memcached",
    "amqp": "rabbitmq", "amqps": "rabbitmq", "kafka": "kafka", "nats": "nats", "neo4j": "neo4j", "neo4j+s": "neo4j",
    "bolt": "neo4j", "clickhouse": "clickhouse", "s3": "s3", "gs": "gcs", "smtp": "smtp", "smtps": "smtp",
}
RE_SCHEME = re.compile(r"(?<![\w+])(postgres(?:ql)?|mysql|mariadb|sqlite|mssql|sqlserver|mongodb(?:\+srv)?|rediss?|memcached|amqps?|kafka|nats|neo4j(?:\+s)?|bolt|clickhouse|s3|gs|smtps?)://", re.I)
RE_JDBC = re.compile(r"\bjdbc:(postgresql|mysql|mariadb|sqlserver|oracle|h2|sqlite)\b", re.I)

# Docker image (last path part, before the tag) -> resource key
IMAGES = {
    "postgres": "postgres", "postgis": "postgres", "timescaledb": "postgres", "mysql": "mysql", "mariadb": "mariadb",
    "mongo": "mongodb", "mongodb": "mongodb", "redis": "redis", "redis-stack": "redis", "valkey": "redis", "keydb": "redis",
    "memcached": "memcached", "rabbitmq": "rabbitmq", "kafka": "kafka", "cp-kafka": "kafka", "nats": "nats",
    "elasticsearch": "elasticsearch", "opensearch": "elasticsearch", "meilisearch": "meilisearch", "typesense": "typesense",
    "minio": "minio", "nginx": "nginx", "traefik": "traefik", "caddy": "caddy", "haproxy": "haproxy", "envoy": "envoy",
    "neo4j": "neo4j", "cassandra": "cassandra", "clickhouse-server": "clickhouse", "dynamodb-local": "dynamodb",
    "keycloak": "keycloak", "prometheus": "prometheus", "grafana": "grafana", "mailhog": "smtp", "mailpit": "smtp",
    "localstack": "aws", "mssql-server": "sqlserver",
}
# images that only support other containers: never drawn
IMAGE_IGNORE = {"zookeeper", "cp-zookeeper", "adminer", "pgadmin4", "phpmyadmin", "redis-commander", "mongo-express",
                "kafka-ui", "flower", "portainer", "busybox", "alpine", "certbot"}

# hosts of well-known APIs called over HTTPS -> resource key
API_HOSTS = {
    "api.stripe.com": "stripe", "api.openai.com": "openai", "api.anthropic.com": "anthropic",
    "generativelanguage.googleapis.com": "gemini", "maps.googleapis.com": "googlemaps", "api.github.com": "github",
    "hooks.slack.com": "slack", "slack.com": "slack", "api.twilio.com": "twilio", "api.sendgrid.com": "sendgrid",
    "api.mailgun.net": "mailgun", "api.cloudinary.com": "cloudinary", "api-inference.huggingface.co": "huggingface",
    "api.paypal.com": "paypal", "api-m.paypal.com": "paypal", "api.razorpay.com": "razorpay",
}
# hosts that appear in code but are not services the project calls
HOST_IGNORE = ("localhost", "127.0.0.1", "0.0.0.0", "example.com", "example.org", "www.w3.org", "w3.org", "json-schema.org",
               "schemas.", "github.com", "githubusercontent.com", "npmjs.com", "pypi.org", "reactjs.org", "react.dev",
               "developer.mozilla.org", "fonts.googleapis.com", "fonts.gstatic.com", "cdn.jsdelivr.net", "unpkg.com",
               "cdnjs.cloudflare.com", "placeholder.com", "via.placeholder.com", "picsum.photos", "images.unsplash.com",
               "stackoverflow.com", "wikipedia.org", "creativecommons.org", "opensource.org", "apache.org", "readthedocs",
               "docs.", "vitejs.dev", "nextjs.org", "tailwindcss.com", "youtube.com", "twitter.com", "x.com",
               "linkedin.com", "facebook.com", "instagram.com", "goo.gl", "bit.ly", "gravatar.com", "shields.io")
