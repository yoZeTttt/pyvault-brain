-- =====================================================================
-- SETUP_SUPABASE.sql
-- Copy semua isi file ini -> Paste di menu "SQL Editor" Supabase -> Klik RUN
-- =====================================================================

-- 1. Tabel untuk menyimpan metadata & hasil bacaan teks AI dari file Cloud Vault
create table if not exists public.pyvault_files (
  id text primary key,
  name text not null,
  storage_path text not null,
  category text not null default 'Dokumen',
  size_bytes bigint not null default 0,
  size_fmt text not null default '0 B',
  created_at_fmt text not null default '',
  summary text not null default '',
  extracted_text text not null default '',
  created_ts timestamptz not null default now()
);

-- 2. Tabel untuk Papan Klip Bersama (Clipboard Sync 24/7 PC <-> HP)
create table if not exists public.pyvault_clipboard (
  id text primary key,
  text text not null,
  source text not null default 'Perangkat',
  created_at text not null default '',
  created_ts timestamptz not null default now()
);

-- 3. Tabel untuk memantau apakah PC Rumah sedang NYALA atau MATI beserta link Tunnel SSD-nya
create table if not exists public.pyvault_pc_status (
  id text primary key,
  tunnel_url text not null default '',
  local_url text not null default '',
  pc_online boolean not null default false,
  updated_ts timestamptz not null default now()
);

-- 4. Buat Bucket Storage bernama 'pyvault-files' otomatis
insert into storage.buckets (id, name, public)
values ('pyvault-files', 'pyvault-files', false)
on conflict (id) do nothing;

-- 5. Berikan izin akses tabel ke service_role API Key Supabase
grant usage on schema public to service_role, anon, authenticated;
grant all on table public.pyvault_files, public.pyvault_clipboard, public.pyvault_pc_status to service_role;

