-- Controle de acesso (privilégio mínimo). Rodar como dono do banco (postgres) no Supabase.
-- A senha do papel leitor é definida fora deste arquivo:
--   alter role leitor_app with password '<defina no SQL Editor, nunca no Git>';

-- 1) Papel exclusivo do app: só leitura do schema b3hist
do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'leitor_app') then
        create role leitor_app login noinherit;
    end if;
end $$;

alter role leitor_app set default_transaction_read_only = on;
alter role leitor_app set statement_timeout = '30s';
alter role leitor_app connection limit 10;

revoke all on schema b3hist from public;
grant usage on schema b3hist to leitor_app;
grant select on all tables in schema b3hist to leitor_app;
alter default privileges in schema b3hist grant select on tables to leitor_app;

-- 2) A API REST pública do Supabase (anon/authenticated) não acessa este schema
revoke all on schema b3hist from anon, authenticated;
revoke all on all tables in schema b3hist from anon, authenticated;

-- 3) RLS ligado em todas as tabelas; só o leitor_app tem política de SELECT
do $$
declare t text;
begin
    for t in select tablename from pg_tables where schemaname = 'b3hist' loop
        execute format('alter table b3hist.%I enable row level security', t);
        execute format('drop policy if exists leitura_app on b3hist.%I', t);
        execute format('create policy leitura_app on b3hist.%I for select to leitor_app using (true)', t);
    end loop;
end $$;
