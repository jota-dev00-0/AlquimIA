create table if not exists conversations (
  id uuid primary key default gen_random_uuid(),
  title text not null,
  channel text not null default 'pwa' check (channel in ('pwa', 'discord')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

create table if not exists messages (
  id uuid primary key default gen_random_uuid(),
  conversation_id uuid not null references conversations(id) on delete cascade,
  role text not null check (role in ('user', 'assistant')),
  content text not null,
  sources jsonb not null default '[]',
  created_at timestamptz not null default now()
);

create index if not exists messages_conversation_created_idx on messages (conversation_id, created_at);
