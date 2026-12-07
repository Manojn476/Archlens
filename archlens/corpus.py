"""Seed training corpus for the layer classifier.

Each example is (path, code, label). The examples are built from curated
naming conventions and code idioms of common stacks (React, Vue, Angular,
Express, NestJS, Flask, Django, FastAPI, Spring, Go, Rails, Laravel ...).
The generator is deterministic (fixed seed), and 1 in 4 examples carries a
deliberately weak path or weak code, so the model learns to use both signals.

Your own corrections from the UI are stored in data/user_labels.jsonl and are
added on top of this corpus when the model is retrained.
"""
import random

NOUNS = (
    "user order product cart payment invoice auth account profile report message "
    "notification inventory customer session comment post article project task ticket "
    "booking review category shipment subscription team"
).split()

ROOTS = ["src", "app", "lib", "pkg", "internal", "server", "backend", "frontend", "client", "web", "core", "modules", "packages"]

NEUTRAL = [
    "import os", "import sys", "const result = []", "let count = 0", "return result",
    "if (!value) return null", "if err != nil { return err }", "for (const item of items) {",
    "for item in items:", "class {N}:", "public class {N} {", "export const {n} = {}",
    "def __init__(self, {n}):", "this.{n} = {n}", "async function load{N}() {", "await Promise.all(tasks)",
    "console.log(value)", "print(value)", "fmt.Println(value)", "package {n}", "namespace App",
    "data = dict()", "Object.keys(obj)", "items.map(x => x.id)", "len(items) > 0", "throw new Error('failed')",
    "raise ValueError('invalid')", "logger.info('done')", "TODO: refactor", "// helper", "# helper",
]

SPECS = {
    "ui": {
        "dirs": ["components", "pages", "views", "screens", "ui", "widgets", "layouts", "containers", "hooks",
                 "frontend", "client", "templates", "features", "app", "routes"],
        "stems": ["{N}Page", "{N}View", "{N}List", "{N}Card", "{N}Form", "{N}Modal", "Navbar", "Header", "Footer",
                  "Sidebar", "Button", "{N}Table", "Dashboard", "{N}Screen", "App", "Layout", "use{N}", "{N}Item",
                  "{N}Detail", "{n}-page", "{n}-list", "{N}Widget", "{n}.component", "+page", "{N}Section", "Avatar",
                  "SearchBar", "{N}Dialog", "Tabs", "Spinner"],
        "exts": ["tsx", "tsx", "jsx", "jsx", "vue", "vue", "svelte", "js", "ts", "dart"],
        "snippets": [
            "import React, { useState, useEffect } from 'react'",
            "const [value, setValue] = useState(null)",
            "useEffect(() => { fetchData() }, [])",
            "return (<div className=\"container\"><h1>{title}</h1></div>)",
            "<button onClick={handleClick}>Submit</button>",
            "export default function {N}Page({ items }) {",
            "<template><div class=\"wrapper\"><slot /></div></template>",
            "export default { name: '{N}', data() { return {} }, computed: {}, methods: {} }",
            "const dispatch = useDispatch(); const items = useSelector(state => state.{n})",
            "@Component({ selector: 'app-{n}', templateUrl: './{n}.component.html' })",
            "ngOnInit(): void { this.load() }",
            "<script setup> import { ref, onMounted } from 'vue' </script>",
            "const Wrapper = styled.div` display: flex; `",
            "<input value={form.name} onChange={e => setName(e.target.value)} />",
            "render() { return <Fragment>{this.props.children}</Fragment> }",
            "Widget build(BuildContext context) { return Scaffold(body: Column(children: [])); }",
            "<Link to=\"/{n}s\">{label}</Link>",
            "const navigate = useNavigate()",
            "className=\"flex items-center gap-2\"",
            "<form onSubmit={handleSubmit}>",
            "<Modal isOpen={open} onClose={() => setOpen(false)}>",
            "{#each items as item}<li>{item.name}</li>{/each}",
            "export let {n};",
            "const { data, isLoading } = useQuery(['{n}s'], fetch{N}s)",
            "<ul>{items.map(item => <{N}Item key={item.id} {...item} />)}</ul>",
            "v-for=\"item in items\" :key=\"item.id\" @click=\"select(item)\"",
            "props: { {n}: Object }, emits: ['update']",
            "aria-label=\"close\" role=\"dialog\"",
            "const ref = useRef(null)",
            "useMemo(() => total(items), [items])",
            "export default function Layout({ children }) { return <main>{children}</main> }",
            "setState({ loading: true })",
        ],
    },
    "api": {
        "dirs": ["routes", "controllers", "api", "handlers", "endpoints", "resolvers", "routers", "rest", "http",
                 "controller", "graphql", "views", "web"],
        "stems": ["{n}_routes", "{n}Routes", "{N}Controller", "{n}.controller", "{n}_controller", "{n}_handler",
                  "{N}Handler", "{n}.routes", "{n}_api", "{n}.resolver", "{N}Resource", "{n}s", "views", "urls",
                  "router", "{n}_views", "{N}Endpoint", "{n}_router", "{N}RestController", "{n}.router", "handlers",
                  "{n}Api", "{n}_endpoints"],
        "exts": ["py", "py", "ts", "ts", "js", "java", "go", "kt", "rb", "php", "cs"],
        "snippets": [
            "@app.route('/{n}s', methods=['GET', 'POST'])",
            "router.get('/{n}s/:id', async (req, res) => {",
            "res.status(200).json({ data })",
            "@RestController @RequestMapping(\"/api/{n}s\")",
            "@GetMapping(\"/{id}\") public ResponseEntity<{N}> get(@PathVariable Long id)",
            "@router.post('/{n}s', response_model={N}Out)",
            "@router.get('/{n}s/{{n}_id}')",
            "router = APIRouter(prefix='/{n}s', tags=['{n}s'])",
            "def {n}_list(request): return JsonResponse(data, safe=False)",
            "func (h *{N}Handler) Get(w http.ResponseWriter, r *http.Request) {",
            "c.JSON(http.StatusOK, gin.H{\"data\": {n}})",
            "app.use('/api/{n}s', {n}Router)",
            "raise HTTPException(status_code=404, detail='{N} not found')",
            "return Response(serializer.data, status=status.HTTP_201_CREATED)",
            "class {N}ViewSet(viewsets.ModelViewSet):",
            "path('{n}s/', views.{n}_list, name='{n}-list')",
            "@Controller('{n}s') export class {N}Controller {",
            "@Post() create(@Body() dto: Create{N}Dto) {",
            "const { id } = req.params",
            "const payload = req.body",
            "next(err)",
            "db: Session = Depends(get_db)",
            "@api_view(['GET', 'POST'])",
            "render json: @{n}, status: :ok",
            "Route::get('/{n}s', [{N}Controller::class, 'index']);",
            "mux.HandleFunc(\"/{n}s\", h.List)",
            "Query: { {n}: (parent, args, ctx) => ctx.{n}Service.findById(args.id) }",
            "return res.status(401).json({ error: 'unauthorized' })",
            "@HttpGet(\"{id}\") public async Task<IActionResult> Get(int id)",
            "[ApiController] [Route(\"api/[controller]\")]",
            "request.args.get('page', 1)",
            "return jsonify({n}.to_dict()), 201",
            "bp = Blueprint('{n}s', __name__, url_prefix='/{n}s')",
            "status_code=status.HTTP_204_NO_CONTENT",
        ],
    },
    "service": {
        "dirs": ["services", "service", "domain", "usecases", "use_cases", "business", "logic", "application",
                 "interactors", "managers", "workers", "jobs", "core", "features"],
        "stems": ["{n}_service", "{N}Service", "{n}.service", "{N}ServiceImpl", "{n}_manager", "{N}Manager",
                  "{n}_usecase", "{N}UseCase", "{n}_logic", "{N}Interactor", "{n}_processor", "{N}Processor",
                  "{n}_workflow", "{n}_job", "{N}Worker", "checkout", "billing", "pricing", "{n}_engine",
                  "{N}Calculator", "{n}_policy", "{n}Service", "create_{n}", "{n}_tasks"],
        "exts": ["py", "py", "ts", "ts", "js", "java", "go", "kt", "rb", "php", "cs"],
        "snippets": [
            "class {N}Service:\n    def __init__(self, repo: {N}Repository):",
            "def create_{n}(self, data): self._validate(data); return self.repo.save({n})",
            "@Service public class {N}Service { private final {N}Repository repository;",
            "@Injectable() export class {N}Service { constructor(private readonly {n}Repository: Repository<{N}>) {}",
            "func (s *{n}Service) Create(ctx context.Context, in Create{N}Input) (*{N}, error) {",
            "if (!{n}) throw new NotFoundException('{N} not found')",
            "total = calculate_total(items) - apply_discount(customer, items)",
            "@Transactional public {N} place{N}({N}Request request)",
            "const {n} = await this.{n}Repository.findOne({ where: { id } })",
            "{n} = self.{n}_repository.get_by_id({n}_id)",
            "self.notifier.send_notification(user, message)",
            "this.events.emit('{n}.created', { id: {n}.id })",
            "def process_payment(self, order, amount):",
            "business rule: cannot cancel a shipped {n}",
            "publisher.publish({N}CreatedEvent({n}.id))",
            "def execute(self, command: Create{N}Command):",
            "class Create{N}UseCase:",
            "return self._mapper.to_dto(entity)",
            "if balance < amount: raise InsufficientFunds()",
            "status = transition(current, next_state)",
            "def handle(self, event):",
            "@shared_task def send_{n}_email({n}_id):",
            "await this.mailer.send({ to: user.email, template: 'welcome' })",
            "func (s *{N}Service) Validate(in *{N}) error {",
            "return this.{n}Repository.save({ ...dto, status: 'pending' })",
            "invoice.total = sum(line.amount for line in invoice.lines)",
            "policy.ensure_can_edit(user, {n})",
            "retry_with_backoff(lambda: gateway.charge(card, amount))",
            "orchestrates the {n} workflow across repositories",
            "def compute_score(self, {n}):",
        ],
    },
    "data": {
        "dirs": ["models", "model", "entities", "entity", "repositories", "repository", "repo", "db", "database",
                 "dao", "schema", "schemas", "migrations", "persistence", "orm", "prisma", "sql", "data", "store"],
        "stems": ["{n}", "{N}", "{n}_model", "{N}Model", "{N}Entity", "{n}.entity", "{n}_repository", "{N}Repository",
                  "{N}Dao", "{n}_dao", "{n}.model", "{n}.schema", "{n}_schema", "schema", "models", "0001_initial",
                  "{n}_migration", "db", "database", "connection", "{n}_store", "{N}RepositoryImpl", "{n}.repository",
                  "{n}Repo", "tables", "base", "seed"],
        "exts": ["py", "py", "ts", "js", "java", "go", "kt", "rb", "php", "cs", "sql"],
        "snippets": [
            "class {N}(Base):\n    __tablename__ = '{n}s'",
            "id = Column(Integer, primary_key=True)",
            "name = models.CharField(max_length=255)",
            "class {N}(models.Model):",
            "@Entity @Table(name = \"{n}s\") public class {N} {",
            "@Id @GeneratedValue(strategy = GenerationType.IDENTITY) private Long id;",
            "@Column(nullable = false)",
            "public interface {N}Repository extends JpaRepository<{N}, Long> {",
            "const {N}Schema = new mongoose.Schema({ name: { type: String, required: true } })",
            "module.exports = mongoose.model('{N}', {N}Schema)",
            "SELECT * FROM {n}s WHERE id = $1",
            "INSERT INTO {n}s (name, created_at) VALUES (?, ?)",
            "CREATE TABLE {n}s (id SERIAL PRIMARY KEY, name VARCHAR(255) NOT NULL);",
            "db.session.add({n}); db.session.commit()",
            "@Column() name: string;",
            "@ManyToOne(() => User, user => user.{n}s)",
            "user_id = Column(Integer, ForeignKey('users.id'))",
            "{n}s = relationship('{N}', back_populates='user')",
            "type {N} struct { ID uint `gorm:\"primaryKey\"` Name string `json:\"name\"` }",
            "db.Where(\"id = ?\", id).First(&{n})",
            "return prisma.{n}.findMany({ where: { deletedAt: null } })",
            "migrations.CreateModel(name='{N}', fields=[('id', models.AutoField(primary_key=True))])",
            "class Migration(migrations.Migration):",
            "op.create_table('{n}s', sa.Column('id', sa.Integer(), nullable=False))",
            "cursor.execute(query, params); rows = cursor.fetchall()",
            "engine = create_engine(DATABASE_URL); SessionLocal = sessionmaker(bind=engine)",
            "has_many :{n}s",
            "belongs_to :user",
            "const { rows } = await pool.query(sql, [id])",
            "await redis.set(key, JSON.stringify(value), 'EX', 3600)",
            "def get_by_id(self, {n}_id): return self.session.query({N}).get({n}_id)",
            "index=True, unique=True, nullable=False",
            "sequelize.define('{n}', { name: DataTypes.STRING })",
            "public DbSet<{N}> {N}s { get; set; }",
            "model {N} { id Int @id @default(autoincrement()) }",
        ],
    },
    "util": {
        "dirs": ["utils", "util", "helpers", "helper", "lib", "common", "shared", "tools", "support", "misc"],
        "stems": ["utils", "helpers", "{n}_utils", "{n}Utils", "format", "formatters", "date_utils", "string_utils",
                  "validators", "validation", "logger", "logging", "crypto", "hash", "parser", "{n}_helper",
                  "{N}Helper", "constants", "errors", "exceptions", "types", "decorators", "retry", "slugify",
                  "paginate", "{N}Utils", "strings", "dates", "security", "http"],
        "exts": ["py", "py", "ts", "ts", "js", "java", "go", "kt", "rb", "php", "cs"],
        "snippets": [
            "def slugify(value: str) -> str:",
            "export function formatDate(date, fmt = 'YYYY-MM-DD') {",
            "return str.charAt(0).toUpperCase() + str.slice(1)",
            "def chunks(lst, n): return [lst[i:i + n] for i in range(0, len(lst), n)]",
            "export const debounce = (fn, ms) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms) } }",
            "logger = logging.getLogger(__name__)",
            "return hashlib.sha256(data.encode()).hexdigest()",
            "EMAIL_RE = re.compile(r'^[^@]+@[^@]+$')",
            "export const isEmpty = (obj) => Object.keys(obj).length === 0",
            "func Contains(s []string, e string) bool {",
            "public static String capitalize(String s)",
            "class AppError extends Error { constructor(message, status) { super(message) } }",
            "class NotFoundError(Exception): pass",
            "export type Nullable<T> = T | null",
            "def retry(times=3, delay=0.5):",
            "@functools.wraps(func)",
            "parseInt(value, 10)",
            "value.trim().toLowerCase()",
            "String(n).padStart(2, '0')",
            "Math.round(value * 100) / 100",
            "datetime.strptime(s, '%Y-%m-%d')",
            "str(uuid.uuid4())",
            "export const sleep = (ms) => new Promise(r => setTimeout(r, ms))",
            "def clamp(value, low, high): return max(low, min(high, value))",
            "MAX_PAGE_SIZE = 100",
            "export function deepClone(o) { return JSON.parse(JSON.stringify(o)) }",
            "def hash_password(password): return bcrypt.hashpw(password.encode(), bcrypt.gensalt())",
            "func FormatMoney(cents int64) string {",
            "new Intl.NumberFormat('en-US', { style: 'currency', currency }).format(amount)",
            "def to_camel(s): parts = s.split('_')",
        ],
    },
    "config": {
        "dirs": ["config", "configs", "settings", "conf", "bootstrap", "setup", "cmd", "startup", "env"],
        "stems": ["config", "settings", "configuration", "app.config", "database.config", "webpack.config",
                  "vite.config", "next.config", "jest.config", "babel.config", "tailwind.config", "main", "index",
                  "app", "server", "wsgi", "asgi", "manage", "setup", "__main__", "Program", "Startup",
                  "Application", "bootstrap", "env", "dependencies", "container", "celery", "gunicorn.conf",
                  "nuxt.config", "rollup.config", "app.module", "main.module", "{n}.config", "production", "development"],
        "exts": ["py", "py", "js", "js", "ts", "ts", "java", "go", "cs", "kt", "rb", "php"],
        "snippets": [
            "DATABASE_URL = os.environ.get('DATABASE_URL')",
            "SECRET_KEY = os.getenv('SECRET_KEY', 'dev')",
            "const PORT = process.env.PORT || 3000",
            "app.listen(PORT, () => console.log(`listening on ${PORT}`))",
            "module.exports = { mode: 'production', entry: './src/index.js', plugins: [] }",
            "export default defineConfig({ plugins: [react()], server: { port: 5173 } })",
            "if __name__ == '__main__':\n    app.run(debug=True)",
            "uvicorn.run('main:app', host='0.0.0.0', port=8000, reload=True)",
            "INSTALLED_APPS = ['django.contrib.admin', 'django.contrib.auth']",
            "MIDDLEWARE = ['django.middleware.security.SecurityMiddleware']",
            "ALLOWED_HOSTS = ['*']",
            "app = Flask(__name__)\napp.config.from_object(Config)",
            "def create_app(config_name='default'):",
            "app.register_blueprint(api_bp, url_prefix='/api')",
            "app.include_router({n}s.router)",
            "public static void main(String[] args) { SpringApplication.run(Application.class, args); }",
            "@SpringBootApplication",
            "func main() { cfg := config.Load(); srv := server.New(cfg); log.Fatal(srv.ListenAndServe()) }",
            "builder.Services.AddDbContext<AppDbContext>(); var app = builder.Build(); app.Run();",
            "require('dotenv').config()",
            "load_dotenv()",
            "class Config:\n    DEBUG = False\n    TESTING = False",
            "ReactDOM.createRoot(document.getElementById('root')).render(<App />)",
            "createApp(App).use(router).use(store).mount('#app')",
            "const app = await NestFactory.create(AppModule); await app.listen(3000)",
            "@Module({ imports: [TypeOrmModule.forRoot()], controllers: [], providers: [] })",
            "viper.SetConfigFile(\".env\"); viper.AutomaticEnv()",
            "setup(name='{n}', version='0.1.0', packages=find_packages())",
            "logging.config.dictConfig(LOGGING)",
            "app.add_middleware(CORSMiddleware, allow_origins=['*'])",
            "class Settings(BaseSettings):\n    database_url: str\n    class Config: env_file = '.env'",
            "os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'project.settings')",
            "application = get_wsgi_application()",
            "export default { testEnvironment: 'jsdom', transform: {} }",
        ],
    },
    "test": {
        "dirs": ["tests", "test", "__tests__", "spec", "specs", "e2e", "integration", "unit", "testing", "cypress", "fixtures"],
        "stems": ["test_{n}", "{n}_test", "{n}.test", "{n}.spec", "{N}Test", "{N}Tests", "{N}Spec", "conftest",
                  "test_{n}_service", "{n}.e2e-spec", "{n}_spec", "fixtures", "factories", "{N}ControllerTest",
                  "{n}.service.spec", "{N}.test", "{N}.spec", "test_api", "test_models", "{N}IntegrationTest"],
        "exts": ["py", "py", "ts", "ts", "tsx", "js", "jsx", "java", "go", "kt", "rb", "php", "cs"],
        "snippets": [
            "def test_create_{n}(client):",
            "assert response.status_code == 200",
            "describe('{N}', () => { it('renders correctly', () => {",
            "expect(result).toEqual(expected)",
            "expect(screen.getByText('Submit')).toBeInTheDocument()",
            "@Test void shouldCreate{N}() { assertEquals(expected, actual); }",
            "func Test{N}(t *testing.T) {",
            "t.Errorf(\"expected %v, got %v\", want, got)",
            "import pytest",
            "@pytest.fixture\ndef client():",
            "with mock.patch('app.services.{n}_service.send') as sent:",
            "const spy = jest.fn()",
            "beforeEach(() => { jest.clearAllMocks() })",
            "afterAll(async () => { await db.close() })",
            "self.assertEqual(resp.status_code, 201)",
            "class {N}TestCase(TestCase):",
            "render(<{N}Page />)",
            "cy.visit('/{n}s')",
            "cy.get('[data-test=submit]').click()",
            "@MockBean private {N}Service {n}Service;",
            "Mockito.when(repo.findById(1L)).thenReturn(Optional.of({n}));",
            "RSpec.describe {N} do",
            "it 'returns ok' do\n  expect(response).to have_http_status(:ok)\nend",
            "await request(app).get('/api/{n}s').expect(200)",
            "sent.assert_called_once_with({n}.id)",
            "vi.mock('../api/{n}s')",
            "test('adds two numbers', () => { expect(add(1, 2)).toBe(3) })",
            "{n} = {N}Factory.build()",
            "@pytest.mark.parametrize('value,expected', [(1, 2)])",
            "assert.Equal(t, want, got)",
            "$this->assertDatabaseHas('{n}s', ['id' => 1]);",
            "[Fact] public void Returns{N}() { Assert.Equal(1, result.Id); }",
        ],
    },
}


def _fill(template, n):
    return template.replace("{N}", n.capitalize()).replace("{n}", n)


def _path(label, rng, neutral):
    spec = SPECS[label]
    n = rng.choice(NOUNS)
    ext = rng.choice(spec["exts"])
    dirs = []
    if rng.random() < 0.6:
        dirs.append(rng.choice(ROOTS))
    if rng.random() < 0.25:
        dirs.append(rng.choice(NOUNS))
    if neutral:
        stem = rng.choice([n, n.capitalize(), n + "s", "index", "main_" + n, n + "_" + rng.choice(NOUNS)])
        if rng.random() < 0.5:
            dirs.append(rng.choice(NOUNS))
    else:
        stem = _fill(rng.choice(spec["stems"]), n)
        if rng.random() < 0.8:
            dirs.append(rng.choice(spec["dirs"]))
        if rng.random() < 0.2:
            dirs.append(n)
    if label == "config" and not neutral and rng.random() < 0.35:
        dirs = dirs[:1]  # entry points and config files often live at the top
    return "/".join(dirs + [stem + "." + ext]), n


# Real files borrow vocabulary from the layers they talk to (a service calls a
# repository, a test exercises the code it tests). Mixing that in keeps the
# task honest: without it every layer is trivially separable.
ADJACENT = {
    "ui": ["api", "util", "config"],
    "api": ["service", "data", "util"],
    "service": ["data", "util", "api"],
    "data": ["util", "config", "service"],
    "util": ["config", "service", "data"],
    "config": ["api", "data", "util", "ui"],
    "test": ["service", "api", "ui", "data"],
}


def _drop(line, rng, rate):
    return " ".join(w for w in line.split(" ") if rng.random() > rate)


def _code(label, rng, n, weak):
    spec = SPECS[label]
    k = 1 if weak else rng.randint(2, 5)
    lines = [_fill(s, n) for s in rng.sample(spec["snippets"], k)]
    borrow = rng.choice([0, 1, 1, 2, 2, 3]) if label == "test" else rng.choice([0, 0, 1, 1, 2])
    for _ in range(borrow):
        other = rng.choice(ADJACENT[label])
        lines.append(_fill(rng.choice(SPECS[other]["snippets"]), n))
    lines += [_fill(s, n) for s in rng.sample(NEUTRAL, rng.randint(1, 3) + (2 if weak else 0))]
    rate = rng.choice([0.0, 0.1, 0.25, 0.4])
    lines = [_drop(l, rng, rate) for l in lines]
    rng.shuffle(lines)
    return "\n".join(lines)


def generate(per_class=320, seed=42):
    """Returns a list of (path, code, label)."""
    rng = random.Random(seed)
    out = []
    for label in SPECS:
        for _ in range(per_class):
            mode = rng.random()
            neutral_path = mode < 0.13
            weak_code = 0.13 <= mode < 0.26
            path, n = _path(label, rng, neutral_path)
            out.append((path, _code(label, rng, n, weak_code), label))
    return out
