-- Single-user AlquimIA push subscriptions, authenticated by APP_TOKEN.
-- Keep existing Supabase Auth subscriptions untouched.
create table if not exists alquimia_push_subscriptions (
 endpoint text primary key,
 subscription jsonb not null,
 created_at timestamptz not null default now()
);
alter table alquimia_push_subscriptions enable row level security;
