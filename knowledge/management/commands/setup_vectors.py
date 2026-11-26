"""One-time local DBA provisioning. Never called by web requests or migrations."""
import getpass
import psycopg
from psycopg import sql
from django.conf import settings
from django.core.management.base import BaseCommand,CommandError

class Command(BaseCommand):
    help="Enable installed pgvector in the clinic DB and a clean test template, using a DBA account."
    def add_arguments(self,parser):
        parser.add_argument('--admin-user',default=getpass.getuser())
        parser.add_argument('--admin-host',default='')
        parser.add_argument('--ask-password',action='store_true')
    def handle(self,*args,**opts):
        db=settings.DATABASES['default']
        if db['ENGINE']!='django.db.backends.postgresql': raise CommandError('PostgreSQL required')
        config={'user':opts['admin_user'],'host':opts['admin_host'],'port':db.get('PORT','5432')}
        if opts['ask_password']: config['password']=getpass.getpass('DBA password: ')
        template=db['TEST']['TEMPLATE']
        with psycopg.connect(**config,dbname='postgres',autocommit=True) as conn:
            if not conn.execute('SELECT 1 FROM pg_database WHERE datname=%s',(template,)).fetchone():
                conn.execute(sql.SQL('CREATE DATABASE {} OWNER {} TEMPLATE template0').format(sql.Identifier(template),sql.Identifier(db['USER'])))
        for name in (db['NAME'],template):
            with psycopg.connect(**config,dbname=name,autocommit=True) as conn:
                conn.execute('CREATE EXTENSION IF NOT EXISTS vector WITH SCHEMA public')
        self.stdout.write(self.style.SUCCESS('pgvector ready. Application role privileges unchanged.'))
