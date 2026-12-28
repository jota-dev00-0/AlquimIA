create table if not exists checkins (
 day date primary key, sleep integer not null check(sleep between 1 and 5),
 mood integer not null check(mood between 1 and 5),
 energy integer not null check(energy between 1 and 5),
 capacity integer not null check(capacity in (2,4,5)),
 updated_at timestamptz not null default now()
);
create table if not exists push_subscriptions (
 endpoint text primary key, subscription jsonb not null
);
create table if not exists routine_deliveries (
 day date not null, channel text not null, delivered_at timestamptz not null default now(),
 primary key(day,channel)
);
alter table checkins enable row level security;
alter table push_subscriptions enable row level security;
alter table routine_deliveries enable row level security;
alter table pending_actions drop constraint if exists pending_actions_kind_check;
alter table pending_actions add constraint pending_actions_kind_check
 check(kind in ('noop_test','notion_plan','calendar_event','notion_adjustment'));
