"""Back up the cloud app schemas and verify a restore in a new local database."""
import argparse
import json, os, subprocess
import re
from tempfile import NamedTemporaryFile
from pathlib import Path
from uuid import uuid4
from dotenv import dotenv_values
from psycopg import connect, sql
from psycopg.conninfo import conninfo_to_dict

parser = argparse.ArgumentParser()
parser.add_argument("--reuse-dump", action="store_true")
args = parser.parse_args()
env = dotenv_values(".env")
pgbin = Path(os.environ.get("LAB14_PG_BIN", "/opt/homebrew/opt/postgresql@17/bin"))
out = Path(".local-backups/lab14")
out.mkdir(mode=0o700, exist_ok=True)
archive = out / "clinic-cloud.dump"
tables = ("knowledge_service", "knowledge_article", "knowledge_chunk")

def counts(c):
    return {t: c.execute(sql.SQL("select count(*) from public.{}").format(sql.Identifier(t))).fetchone()[0] for t in tables}

with connect(env["DATABASE_URL"], sslmode="require") as c:
    cloud = counts(c)
    vector_schema = c.execute("select n.nspname from pg_extension e join pg_namespace n on n.oid=e.extnamespace where e.extname=%s", ("vector",)).fetchone()[0]
    sizes = c.execute("select pg_database_size(current_database()), pg_total_relation_size('public.knowledge_chunk'), pg_relation_size('public.chunk_embedding_hnsw')").fetchone()
    nulls = c.execute("select (select count(*) from knowledge_service where embedding is null), (select count(*) from knowledge_chunk where embedding is null)").fetchone()

params = conninfo_to_dict(env["DATABASE_URL"])
credentials = {**os.environ, "PGHOST":params["host"],"PGPORT":params.get("port","5432"),"PGUSER":params["user"],"PGPASSWORD":params["password"],"PGDATABASE":params.get("dbname","postgres"),"PGSSLMODE":"require"}
if not args.reuse_dump:
    subprocess.run([pgbin/"pg_dump","-Fc","--no-owner","--no-acl","-n","public","-n","clinic_reports","-f",archive],env=credentials,check=True)
archive.chmod(0o600)
name = "clinic_restore14_" + uuid4().hex[:8]
with connect(dbname="postgres",autocommit=True) as admin:
    admin.execute(sql.SQL("create database {} template template0").format(sql.Identifier(name)))
try:
    with connect(dbname=name,autocommit=True) as c:
        c.execute("create schema if not exists extensions")
        c.execute(sql.SQL("create extension vector with schema {}").format(sql.Identifier(vector_schema)))
    toc = subprocess.check_output([pgbin/"pg_restore", "-l", archive], text=True)
    with NamedTemporaryFile(mode="w", suffix=".toc") as restore_list:
        for entry in toc.splitlines():
            if not re.search(r" SCHEMA - public(?: |$)", entry):
                restore_list.write(entry + "\n")
        restore_list.flush()
        ddl_and_data = subprocess.check_output(
            [pgbin/"pg_restore", "--no-owner", "--no-acl", "-L", restore_list.name,
             "--file=-", archive], text=True,
        )
        # Supabase's column-version metadata is not part of upstream PostgreSQL.
        ddl_and_data = re.sub(
            r"(?m)^ALTER TABLE ONLY [^\n]+ ALTER COLUMN [^\n]+ SET \(pg_attver=\d+\);\n",
            "", ddl_and_data,
        )
        subprocess.run(
            [pgbin/"psql", "-X", "--quiet", "--single-transaction",
             "--set=ON_ERROR_STOP=1", "-d", name], input=ddl_and_data, text=True, check=True,
        )
    with connect(dbname=name) as c:
        restored = counts(c)
        dimensions = c.execute(sql.SQL("select distinct {}.vector_dims(embedding) from knowledge_chunk").format(sql.Identifier(vector_schema))).fetchall()
    assert restored == cloud and dimensions == [(384,)] and nulls == (0,0)
finally:
    with connect(dbname="postgres",autocommit=True) as admin:
        admin.execute(sql.SQL("drop database {}").format(sql.Identifier(name)))
with connect(dbname=env["DB_NAME"],user=env["DB_USER"],password=env["DB_PASSWORD"],host=env.get("DB_HOST","127.0.0.1"),port=env.get("DB_PORT","5432")) as c:
    local = counts(c)
summary = dict(local=local,cloud=cloud,restored=restored,dimensions=384,null_vectors=list(nulls),database_bytes=sizes[0],chunk_bytes=sizes[1],hnsw_bytes=sizes[2],dump_bytes=archive.stat().st_size)
(out/"restore.json").write_text(json.dumps(summary,indent=2)+"\n")
print(summary)
