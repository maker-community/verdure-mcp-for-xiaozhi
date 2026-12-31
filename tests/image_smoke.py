"""Start the release image on an isolated bridge. No external identity or device calls."""
from website import container, sp, secrets, ExitStack

with ExitStack() as stack:
    name="hub-"+secrets.token_hex(6)
    password=secrets.token_hex(18)
    sp.run(["docker","network","create","--internal",name],check=True,stdout=sp.DEVNULL)
    stack.callback(sp.run,["docker","network","rm",name],stdout=sp.DEVNULL)
    pg=container(stack,"--network",name,"--network-alias","db","-e","POSTGRES_PASSWORD="+password,"postgres:16-alpine")
    container(stack,"--network",name,"--network-alias","cache","redis:7.4-alpine3.21")
    sp.run(["docker","exec",pg,"sh","-ec","until pg_isready -h localhost -U postgres; do sleep 1; done; createdb -U postgres mcpdb; createdb -U postgres identitydb"],check=True,timeout=60)
    settings=["Database__Provider=PostgreSQL","ConnectionStrings__Redis=cache:6379",
              "Oidc__Authority=http://127.0.0.1:8080","Oidc__Realm=fixture","Oidc__ClientId=fixture",
              "Oidc__RequireHttpsMetadata=false","KeysDirectory=/app/keys"]
    for db in ["mcpdb","identitydb"]:
        settings.append(f"ConnectionStrings__{db}=Host=db;Database={db};Username=postgres;Password={password}")
    app=container(stack,"--network",name,*[arg for item in settings for arg in ("-e",item)],"verdure-hub:ssr-check")
    sp.run(["docker","exec",app,"sh","-ec",'''
    test ! -e /app/wwwroot/appsettings.json
    test ! -e /app/appsettings.Development.json
    test ! -e /app/wwwroot/_framework
    test ! -e /app/wwwroot/index.html
    test -z "$(find /app -name '*.wasm' -o -name '*.pfx' -o -name '*.pem' -o -name '.env')"
    url=http://localhost:5241
    for i in $(seq 1 60); do curl -fs "$url/api/health" && break; sleep 1; done
    curl -fs "$url/api/health" | grep -q healthy
    curl -fs "$url/" | grep -q 'id="features"'
    test "$(curl -s -o /dev/null -w '%{http_code}' "$url/missing")" = 404
    test "$(curl -s -o /dev/null -w '%{http_code}' "$url/dashboard")" = 302
    test -n "$(ls /app/keys/*.xml)"
    echo "Image smoke passed"
    '''],check=True,timeout=80)
