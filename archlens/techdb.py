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
    order = ["Frontend", "Backend", "Data", "Auth", "Messaging", "Cloud", "ML / Data science", "Mobile", "Testing", "Build", "Infrastructure"]
    return sorted(found.values(), key=lambda t: (order.index(t["category"]) if t["category"] in order else 99, t["name"]))
