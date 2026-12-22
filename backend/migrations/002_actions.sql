create table if not exists app_settings (
 key text primary key, value jsonb not null
);
create table if not exists pending_actions (
 id uuid primary key default gen_random_uuid(),
 conversation_id uuid references conversations(id) on delete cascade,
 message_id uuid references messages(id) on delete cascade,
 kind text not null check (kind in ('noop_test','notion_plan','calendar_event')),
 payload jsonb not null,
 status text not null default 'pending' check (status in ('preparing','pending','processing','approved','rejected','failed')),
 result jsonb not null default '{}', error_code text,
 approved_at timestamptz, created_at timestamptz not null default now(),
 updated_at timestamptz not null default now()
);
create index if not exists pending_actions_conversation_idx on pending_actions(conversation_id, created_at);
create table if not exists oauth_states (
 nonce text primary key, expires_at timestamptz not null
);
create table if not exists google_connection (
 id integer primary key check (id=1), email text not null,
 tokens text not null, updated_at timestamptz not null default now()
);

-- Only the server database role accesses these tables; never PostgREST clients.
alter table app_settings enable row level security;
alter table pending_actions enable row level security;
alter table oauth_states enable row level security;
alter table google_connection enable row level security;
