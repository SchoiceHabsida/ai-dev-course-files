import hashlib
import json
import os
import re
import secrets
import subprocess
import sys
import tempfile
import time

import httpx2
from dotenv import dotenv_values

URL = "http://127.0.0.1:8000"
RUN = secrets.token_hex(4)
ROW = {"name": f"check.example product {RUN}", "category": "Check", "price": 1.5, "stock": 7}
FILES = ["Dockerfile", "compose.yaml", ".dockerignore", ".env.example", "README.md", "sql/schema.sql", "sql/seed.sql",
         "main.py", "auth.py", "database.py", "models.py", "requirements.txt"]
NAMES = ["DATABASE_URL", "SECRET_KEY", "POSTGRES_PASSWORD"]
SECRET_NAME = re.compile(r"SECRET|PASSWORD|PASSWD|TOKEN|DATABASE_URL|(^|_)KEY($|_)|(^|_)PASS($|_)", re.IGNORECASE)
FALLBACK = re.compile(r"\|\|\s*exit\s+1\b")
RECORD = os.path.join(tempfile.gettempdir(), "check_project3_" + hashlib.sha256(os.getcwd().encode()).hexdigest()[:12] + ".json")
USAGE = """Use one of these:
  python check_project3.py          all parts
  python check_project3.py 1        the files of the repository
  python check_project3.py 2        the stack that runs
  python check_project3.py clean    remove the product of a check that stopped in the middle
Part 3 runs only with all parts. Add the word yes to start part 3 with no question."""
results = []
env = {}
engine = None


def safe(value):
    shown = str(value)
    for name in ["SECRET_KEY", "DATABASE_URL", "TEST_DATABASE_URL"]:
        if env.get(name):
            shown = shown.replace(env[name], "<" + name + ">")
    shown = re.sub(r"://[^/\s@]+@", "://<user and password>@", shown)
    if len(env.get("POSTGRES_PASSWORD") or "") >= 6:
        shown = shown.replace(env["POSTGRES_PASSWORD"], "<POSTGRES_PASSWORD>")
    return shown


def report(name, passed, expected, received):
    results.append(bool(passed))
    print("OK  " if passed else "FAIL", name)
    if not passed:
        print("       expected:", safe(expected))
        print("       received:", safe(received))
    return passed


def sh(*words, timeout=60, stdin=None):
    try:
        done = subprocess.run(words, capture_output=True, text=True, timeout=timeout, input=stdin)
    except subprocess.TimeoutExpired:
        return 1, f"no answer after {timeout} seconds"
    except FileNotFoundError:
        return 127, f"the program {words[0]} is not installed"
    return done.returncode, (done.stdout + done.stderr).strip()


def get(path):
    try:
        response = httpx2.get(URL + path, timeout=10)
    except httpx2.TimeoutException:
        return 0, "no response in 10 seconds"
    except httpx2.HTTPError:
        return 0, "no connection"
    try:
        return response.status_code, response.json()
    except ValueError:
        return response.status_code, "a body that is not JSON"


def short(received):
    status, body = received
    if status == 0:
        return body
    keys = "the keys " + ", ".join(sorted(body)) if isinstance(body, dict) else type(body).__name__
    return f"the status code {status}, a body with {keys}"


def wait_for(path, code, seconds):
    end = time.time() + seconds
    received = get(path)
    while received[0] != code and time.time() < end:
        time.sleep(2)
        received = get(path)
    return received


def services():
    code, out = sh("docker", "compose", "ps", "--all", "--format", "json")
    found = {}
    for line in out.splitlines():
        if line.startswith("{"):
            entries = [json.loads(line)]
        elif line.startswith("["):
            entries = json.loads(line)
        else:
            continue
        for entry in entries:
            found[entry["Service"]] = (entry["State"], entry["Health"])
    return found


def wait_healthy(seconds):
    end = time.time() + seconds
    found = services()
    while time.time() < end and not all(found.get(name) == ("running", "healthy") for name in ["api", "db"]):
        if any(found.get(name, ("exited", ""))[0] != "running" for name in ["api", "db"]):
            break
        time.sleep(3)
        found = services()
    return found


def container(service):
    code, out = sh("docker", "compose", "ps", "-q", service)
    return out.splitlines()[0] if code == 0 and out else ""


def data_volume(container_id):
    code, out = sh("docker", "inspect", container_id, "--format", "{{json .Mounts}}")
    try:
        mounts = json.loads(out)
    except ValueError:
        return ""
    return next((mount.get("Name", "") for mount in mounts if mount.get("Destination") == "/var/lib/postgresql/data"), "")


def read(path):
    try:
        with open(path, encoding="utf-8") as file:
            return file.read()
    except (OSError, UnicodeDecodeError):
        return ""


def git_files_with(value, where):
    code, out = sh("git", "grep", "-I", "-l", "-F", "-f", "-", *where, stdin=value + "\n")
    return sorted({line.split(":")[-1] for line in out.splitlines()}) if code == 0 else []


def stage_1():
    print("Part 1: the files of the repository (R-1, R-2 and R-5)")
    code, out = sh("git", "ls-files")
    report("R-2   the folder is a Git repository", code == 0, "a repository (git init)", "no repository")
    tracked = out.splitlines() if code == 0 else []
    missing = [name for name in FILES if name not in tracked]
    report("R-5   the files of the project are in the repository", not missing, "these files in `git ls-files`: " + ", ".join(FILES), "missing: " + ", ".join(missing))
    words = read("README.md").lower()
    report("R-5   README.md says how to start and how to stop", "docker compose up" in words and "docker compose down" in words,
           "a text with the commands docker compose up and docker compose down", "a command is missing")
    example = dotenv_values(".env.example") if os.path.isfile(".env.example") else {}
    no_name = [name for name in NAMES + ["TEST_DATABASE_URL"] if name not in example]
    report("R-2   .env.example has each name of .env", not no_name, "the names " + ", ".join(NAMES + ["TEST_DATABASE_URL"]), "missing: " + ", ".join(no_name))
    same = [name for name in ["SECRET_KEY", "POSTGRES_PASSWORD"] if example.get(name) and example.get(name) == env.get(name)]
    report("R-2   .env.example has no real value", not same, "a word such as <password> in the place of each value", "the same value as in .env for: " + ", ".join(same))
    inside = [name for name in tracked if ".env" in name.split("/")]
    report("R-2   no file .env is in the repository", not inside, "no .env in `git ls-files`", ", ".join(inside))
    code, out = sh("git", "log", "--all", "--oneline", "--", ".env", "*/.env")
    report("R-2   .env was never in a commit", out == "", "no commit with .env", f"{len(out.splitlines())} commits with .env")
    code, out = sh("git", "rev-list", "--all", "--max-count=300")
    commits = out.split() if code == 0 else []
    key = env["SECRET_KEY"]
    with_key = sorted(set(git_files_with(key, ["--cached"]) + (git_files_with(key, commits) if commits else [])) | {name for name in tracked if key in read(name)})
    report("R-2   no file and no commit has the value of SECRET_KEY", not with_key, "no file with the key", "the key is in: " + ", ".join(with_key))
    password = re.escape(env["POSTGRES_PASSWORD"])
    pattern = re.compile(r"POSTGRES_PASSWORD\s*[:=]\s*[\"']?" + password + r"[\"']?\s*(#.*)?$|:" + password + "@", re.MULTILINE)
    code, out = sh("git", "ls-files", "--cached")
    staged = [name for name in tracked if pattern.search(sh("git", "show", ":" + name)[1])]
    with_password = sorted(set(staged) | {name for name in tracked if pattern.search(read(name))})
    report("R-2   no file of the repository has the password of the database", not with_password, "the password only in .env", "the password is in: " + ", ".join(with_password))
    stages = re.findall(r"^\s*FROM\s+(?:--platform=\S+\s+)?(\S+)", read("Dockerfile"), re.MULTILINE | re.IGNORECASE)
    image = stages[-1] if stages else ""
    name, colon, tag = image.split("/")[-1].partition(":")
    report("R-1   the Dockerfile starts from a Python image with a fixed tag", name == "python" and tag not in ["", "latest"], "FROM python with a tag such as 3.14-slim", f"FROM {image}")
    named = re.findall(r"^\s*(?:ENV|ARG)\s+([A-Za-z_][A-Za-z0-9_]*)", read("Dockerfile"), re.MULTILINE | re.IGNORECASE)
    risky = [word for word in named if SECRET_NAME.search(word)]
    report("R-2   the Dockerfile has no ENV or ARG line for a secret", not risky, "no such line", "lines for: " + ", ".join(risky))
    lines = [line.strip() for line in read(".dockerignore").splitlines() if line.strip() and not line.strip().startswith("#")]
    ignored = [re.sub(r"^\*\*/", "", line).strip("/") for line in lines if not line.startswith("!")]
    lost = [name for name in [".env", ".venv", ".git"] if name not in ignored]
    back = [line for line in lines if line.startswith("!") and ".env" in line and line.lstrip("!").strip("/") != ".env.example"]
    report("R-2   .dockerignore has .env, .venv and .git", not lost and not back, "lines for .env, .venv/ and .git/, and no line with ! for them (!.env.example is allowed)", "missing: " + ", ".join(lost + back))


def health_test(service):
    test = service.get("healthcheck", {}).get("test", [])
    return [test] if isinstance(test, str) else list(test)


def test_command(service):
    test = health_test(service)
    if test[:1] == ["CMD"]:
        return test[1:]
    return ["sh", "-c", " ".join(test[1:] if test[:1] == ["CMD-SHELL"] else test)]


def probe(name, service):
    code, out = sh("docker", "compose", "exec", "-T", name, *test_command(service))
    return code


def database_of_stack():
    code, out = sh("docker", "compose", "exec", "-T", "db", "psql", "-U", engine.url.username or "postgres", "-d", engine.url.database or "postgres",
                   "-tAc", "SELECT system_identifier FROM pg_control_system()")
    return out.strip() if code == 0 and out.strip().isdigit() else ""


def same_database(connection, wanted):
    from sqlalchemy import text
    found = connection.execute(text("SELECT system_identifier::text, current_database() FROM pg_control_system()")).one()
    return bool(wanted) and found[0] == wanted and found[1] == engine.url.database


def gate():
    wanted = database_of_stack()
    try:
        with engine.connect() as connection:
            return wanted if same_database(connection, wanted) else ""
    except Exception:
        return ""


def stage_2(config):
    print("Part 2: the stack that runs (FR-1, FR-2, FR-4, FR-5, FR-6, R-1, R-2 and R-3)")
    from sqlalchemy import text
    api = config["services"]["api"]
    db = config["services"]["db"]
    found = wait_healthy(90)
    for name in ["db", "api"]:
        report(f"FR-5  the service {name} runs and is healthy", found.get(name) == ("running", "healthy"), "running, healthy", found.get(name, "no container"))
    code, plan = sh("docker", "compose", "up", "-d", "--no-build", "--dry-run")
    old = sorted({name for name in ["db", "api"] for line in plan.splitlines() if f"-{name}-" in line and ("Recreate" in line or "Create" in line)})
    if code != 0:
        old = ["the check cannot ask Compose"]
    report("FR-1  the containers were made from the compose.yaml of now", not old, "no change in compose.yaml or .env after the start",
           "changed after the start: " + ", ".join(old) + ". Run docker compose up -d --wait, then run the check again")
    api_test = " ".join(health_test(api))
    report("FR-5  the health check of api calls /health", "/health" in api_test and "||" not in FALLBACK.sub("", api_test), "a test that calls /health, with no || (|| exit 1 is allowed)", "another test")
    db_test = " ".join(health_test(db))
    report("FR-5  the health check of db uses pg_isready", "pg_isready" in db_test and "||" not in FALLBACK.sub("", db_test), "a test with pg_isready, with no || (|| exit 1 is allowed)", "another test")
    for name, service in [("api", api), ("db", db)]:
        report(f"FR-5  the health check of {name} passes now", probe(name, service) == 0, "a command that works", "a command that fails")
    condition = api.get("depends_on", {}).get("db", {}).get("condition")
    report("FR-5  api waits until db is healthy", condition == "service_healthy", "depends_on db with condition: service_healthy", condition)
    data = [volume for volume in db.get("volumes", []) if volume.get("target") == "/var/lib/postgresql/data"]
    report("FR-3  the data of db is in a named volume", bool(data) and data[0].get("type") == "volume" and bool(data[0].get("source")),
           "a named volume at /var/lib/postgresql/data", "no named volume there")
    start = [volume for volume in db.get("volumes", []) if volume.get("target") == "/docker-entrypoint-initdb.d"]
    right = bool(start) and start[0].get("type") == "bind" and os.path.realpath(start[0].get("source", "")) == os.path.realpath("sql") and start[0].get("read_only") is True
    report("FR-2  db gets the folder sql at /docker-entrypoint-initdb.d, read only", right, "the line ./sql:/docker-entrypoint-initdb.d:ro", "no such line")
    for name, service in [("api", api), ("db", db)]:
        report(f"FR-6  the service {name} has restart: unless-stopped", service.get("restart") == "unless-stopped", "unless-stopped", service.get("restart", "no line restart"))
    tag = db.get("image", "").split("/")[-1].partition(":")[2]
    report("R-1   the image of db has a fixed tag", tag not in ["", "latest"], "an image with a tag such as pgvector/pgvector:pg16", db.get("image", "no image"))
    open_ports = [f"{name}: {port.get('published')}" for name, service in config["services"].items() for port in service.get("ports", []) if port.get("host_ip") != "127.0.0.1"]
    report("R-3   each published port is on 127.0.0.1 only", not open_ports and bool(api.get("ports")) and bool(db.get("ports")), "127.0.0.1 before each port of each service", open_ports or "a service with no port")
    api_port = [port for port in api.get("ports", []) if str(port.get("published")) == "8000"]
    report("FR-1  api is on the port 8000 of your computer", bool(api_port), "127.0.0.1:8000 for the port of the API", "no such port")
    code, status = sh("docker", "compose", "exec", "-T", "api", "cat", "/proc/1/status")
    uid = re.search(r"^Uid:\s+\d+\s+(\d+)", status, re.MULTILINE)
    report("R-1   the process of the API does not run as root", bool(uid) and uid.group(1) != "0", "a user id that is not 0", "the user id " + (uid.group(1) if uid else "unknown"))
    code, command = sh("docker", "compose", "exec", "-T", "api", "cat", "/proc/1/cmdline")
    words = command.split("\0")
    first = os.path.basename(words[0]) if words else ""
    direct = (first.startswith("python") or first == "fastapi") and "run" in words and "dev" not in words and any(os.path.basename(word) == "fastapi" for word in words)
    report("R-1   the first process of api is `fastapi run`", direct, 'CMD ["fastapi", "run", ...] in the form with [ ]', "another first process: " + first)
    code, out = sh("docker", "compose", "exec", "-T", "api", "find", "/", "-xdev", "(", "-name", ".env", "-o", "-name", ".env.*", "-o", "-name", ".git", "-o", "-name", ".venv", ")", "-not", "-name", ".env.example")
    inside = [line for line in out.splitlines() if line.startswith("/") and not line.startswith("/proc")]
    report("R-2   the image has no .env, .venv or .git", not inside, "no such file or folder in the container", ", ".join(inside[:5]))
    code, image = sh("docker", "inspect", container("api") or "none", "--format", "{{.Image}}")
    code, settings = sh("docker", "image", "inspect", image, "--format", "{{json .Config.Env}}")
    code2, history = sh("docker", "history", "--no-trunc", "--format", "{{.CreatedBy}}", image)
    try:
        saved = [entry.split("=")[0] for entry in json.loads(settings)]
    except ValueError:
        saved = ["the check cannot read the image"]
    saved += re.findall(r"\b(?:ENV|ARG)\s+([A-Za-z_][A-Za-z0-9_]*)", history)
    baked = sorted({name for name in saved if SECRET_NAME.search(name) and not name.startswith("PYTHON_") and name != "GPG_KEY"})
    if env["SECRET_KEY"] in settings + history:
        baked.append("the value of SECRET_KEY")
    report("R-2   the image has no secret in its settings or its build steps", not baked, "no secret in the image", ", ".join(baked))
    received = get("/health")
    report("FR-4  GET /health answers 200", received == (200, {"status": "ok"}), 'the status code 200 and the body {"status": "ok"}', short(received))
    if not report("FR-1  the DATABASE_URL of .env goes to the database of the service db", bool(gate()),
                  "the published port of db, and the database that the API uses", "another database, or no connection"):
        return
    with engine.connect() as connection:
        counts = connection.execute(text("SELECT (SELECT count(*) FROM users), (SELECT count(*) FROM products), (SELECT count(*) FROM orders)")).one()
        report("FR-2  the database of the stack has users, products and orders", all(count > 0 for count in counts), "rows in the three tables", f"{counts[0]} users, {counts[1]} products, {counts[2]} orders")
        status, body = get("/products?limit=1")
        items = body.get("items") if isinstance(body, dict) else None
        item = items[0] if isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict) else {}
        row = connection.execute(text("SELECT id, name, category, price, stock FROM products WHERE id = :id"), {"id": item.get("id", 0)}).one_or_none()
        same = row is not None and item == {"id": row[0], "name": row[1], "category": row[2], "price": float(row[3]), "stock": row[4]}
        report("FR-1  the API reads the database of the stack", status == 200 and same and body.get("total") == counts[1],
               "one product with the values of its row, and the total of the table", short((status, body)))


def record(data=None):
    if data is not None:
        with open(RECORD, "w", encoding="utf-8") as file:
            json.dump(data, file)
    try:
        with open(RECORD, encoding="utf-8") as file:
            return json.load(file)
    except (OSError, ValueError):
        return None


def add_product(wanted):
    from sqlalchemy import text
    record({"database": wanted, "name": ROW["name"], "id": None})
    with engine.begin() as connection:
        if not same_database(connection, wanted):
            raise RuntimeError("The database changed. The check stops before it writes.")
        product_id = connection.execute(text("INSERT INTO products (name, category, price, stock) VALUES (:name, :category, :price, :stock) RETURNING id"), ROW).scalar()
    record({"database": wanted, "name": ROW["name"], "id": product_id})
    return product_id


def read_product(product_id):
    from sqlalchemy import text
    engine.dispose()
    with engine.connect() as connection:
        row = connection.execute(text("SELECT id, name, category, price, stock FROM products WHERE id = :id"), {"id": product_id}).one_or_none()
    return None if row is None else {"id": row[0], "name": row[1], "category": row[2], "price": float(row[3]), "stock": row[4]}


def remove_product():
    from sqlalchemy import text
    saved = record()
    if not saved:
        print("The check has no record of a product. It removes nothing.")
        return True
    engine.dispose()
    wanted = database_of_stack()
    try:
        with engine.begin() as connection:
            if wanted != saved["database"] or not same_database(connection, wanted):
                print("The database is not the database of the run that made the product. The check removes nothing.")
                return False
            if saved["id"] is None:
                count = connection.execute(text("DELETE FROM products WHERE name = :name AND category = 'Check'"), saved).rowcount
            else:
                count = connection.execute(text("DELETE FROM products WHERE id = :id AND name = :name AND category = 'Check'"), saved).rowcount
    except Exception as error:
        print("The check cannot remove its product:", type(error).__name__)
        return False
    os.remove(RECORD)
    print(f"The check removed {count} product, with the name {saved['name']}." if count == 1 else f"The product {saved['name']} is not in the database. Nothing to remove.")
    return True


def stage_3(config, wanted):
    print("Part 3: stop and start (FR-3, FR-4 and FR-5)")
    api = config["services"]["api"]
    before = {name: container(name) for name in ["api", "db"]}
    volume = data_volume(before["db"])
    stopped = False
    product_id = add_product(wanted)
    expected = {"id": product_id, **ROW}
    try:
        received = get(f"/products/{product_id}")
        if not report("FR-1  the API returns the product that the check saved", received == (200, expected), "the status code 200 and the values of the new row", short(received)):
            return
        received = get("/products/0")
        report("FR-1  the API has no product with the id 0", received[0] == 404, "the status code 404", short(received))
        stopped = True
        code, out = sh("docker", "compose", "stop", "db", timeout=120)
        report("FR-4  `docker compose stop db` works", code == 0, "the exit code 0", f"the exit code {code}")
        received = wait_for("/health", 503, 20)
        report("FR-4  GET /health answers 503 when db is stopped", received == (503, {"detail": "The database does not answer"}),
               'the status code 503 and the body {"detail": "The database does not answer"}', short(received))
        code = probe("api", api)
        report("FR-5  the health check of api fails when db is stopped", code not in [0, 126, 127], "a command that runs and fails", f"the exit code {code}")
        state = services().get("api", ("no container", ""))[0]
        report("FR-4  api still runs when db is stopped", state == "running", "running", state)
        code, out = sh("docker", "compose", "start", "db", timeout=120)
        report("FR-4  `docker compose start db` works", code == 0, "the exit code 0", f"the exit code {code}")
        received = wait_for("/health", 200, 90)
        report("FR-4  GET /health answers 200 again after db starts", received == (200, {"status": "ok"}), 'the status code 200 and the body {"status": "ok"}', short(received))
        code, out = sh("docker", "compose", "down", timeout=180)
        report("FR-3  `docker compose down` works", code == 0, "the exit code 0", f"the exit code {code}")
        code, out = sh("docker", "compose", "up", "-d", "--wait", timeout=300)
        stopped = False
        report("FR-1  `docker compose up -d --wait` starts the stack again", code == 0, "both services healthy", f"the exit code {code}. Run the command, and read its output")
        after = {name: container(name) for name in ["api", "db"]}
        report("FR-3  the two containers are new", all(after[name] and after[name] != before[name] for name in after), "two new containers", "an old container, or no container")
        report("FR-3  the new db uses the same volume", bool(volume) and data_volume(after["db"]) == volume, f"the volume {volume}", data_volume(after["db"]) or "no named volume")
        received = wait_for(f"/products/{product_id}", 200, 30)
        report("FR-3  the API still returns the product after `down` and `up`", received == (200, expected), "the status code 200 and the same values", short(received))
        report("FR-3  the row is the same in the database", read_product(product_id) == expected, "the same values", "another row, or no row")
    except KeyboardInterrupt:
        print("\nYou stopped the check. It starts your stack again and removes its product. Wait.")
        results.append(False)
    finally:
        if stopped:
            sh("docker", "compose", "up", "-d", "--wait", timeout=300)
        if not remove_product():
            print("Start the stack with: docker compose up -d --wait")
            print("Then run: python check_project3.py clean")


def load():
    global env, engine
    env = dotenv_values(".env") if os.path.isfile(".env") else {}
    if not all(env.get(name) for name in NAMES):
        print("The check needs the file .env in this folder, with " + ", ".join(NAMES) + ".")
        sys.exit(1)
    from database import engine as course_engine
    engine = course_engine


def compose_config():
    code, out = sh("docker", "compose", "config", "--format", "json")
    try:
        config = json.loads(out) if code == 0 else None
    except ValueError:
        config = None
    if config is None:
        print("The check cannot read compose.yaml. Run `docker compose config -q` and read the error.")
        sys.exit(1)
    names = sorted(config.get("services", {}))
    if "api" not in names or "db" not in names:
        print("compose.yaml must have the services api and db (FR-1). It has: " + ", ".join(names) + ".")
        print("Give the two services these names. Then correct the host in DATABASE_URL and the name under depends_on.")
        sys.exit(1)
    return config


def main(words):
    yes = "yes" in words
    words = [word for word in words if word != "yes"]
    if words not in [[], ["1"], ["2"], ["1", "2"], ["clean"]]:
        print(USAGE)
        sys.exit(2)
    load()
    if words == ["clean"]:
        compose_config()
        sys.exit(0 if remove_product() else 1)
    if words in [[], ["1"], ["1", "2"]]:
        stage_1()
    if words == ["1"]:
        return finish("part 1")
    config = compose_config()
    if get("/health")[0] == 0 and wait_for("/health", 200, 20)[0] == 0:
        print("The check gets no response from", URL)
        print("Run `docker compose ps -a`, and read the log: docker compose logs --tail 30 api")
        print("If the stack does not run, start it: docker compose up -d --wait")
        print("The check changed nothing.")
        sys.exit(1)
    stage_2(config)
    if words:
        return finish("part " + " and ".join(words))
    if not all(results):
        print("Part 3 did not run. It stops your stack, so parts 1 and 2 must pass first.")
        return finish("")
    if record():
        print("A check stopped in the middle before. Run first: python check_project3.py clean")
        sys.exit(1)
    wanted = gate()
    print(f"Part 3 stops and starts the stack {config.get('name')} of this folder. It saves one product and removes it again.")
    if not yes and input("Type yes to go on: ").strip().lower() != "yes":
        print("Part 3 did not run. The check changed nothing.")
        return finish("")
    stage_3(config, wanted)
    finish("all")


def finish(parts):
    failed = results.count(False)
    if failed:
        print(f"{failed} of {len(results)} checks failed.")
        sys.exit(1)
    if parts == "all":
        print("The check does not read your README and your commits. Your reviewer checks the rules R-4, R-5 and R-6.")
        print(f"All {len(results)} checks passed.")
    elif parts:
        print(f"All {len(results)} checks of {parts} passed. Run the check with no number for all parts.")
    else:
        print(f"The {len(results)} checks of parts 1 and 2 passed.")
        sys.exit(1)


try:
    main(sys.argv[1:])
except KeyboardInterrupt:
    print("\nYou stopped the check.")
    sys.exit(1)
