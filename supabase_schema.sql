-- =============================================================================
-- Ad Studio Database Schema & Migration for Supabase PostgreSQL
-- Run this script in the Supabase SQL Editor:
-- https://supabase.com/dashboard/project/mtwmemljlnoivdnstqbx/sql/new
-- =============================================================================

-- 1. Create or update saved_creatives table
CREATE TABLE IF NOT EXISTS public.saved_creatives (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id UUID,
    user_email TEXT,
    type TEXT NOT NULL DEFAULT 'image',
    title TEXT NOT NULL,
    prompt TEXT NOT NULL,
    media_url TEXT NOT NULL,
    aspect_ratio TEXT DEFAULT '9:16',
    model_params JSONB DEFAULT '{}'::jsonb,
    tags TEXT[] DEFAULT ARRAY[]::TEXT[],
    reference_images JSONB DEFAULT '[]'::jsonb,
    folder_id TEXT DEFAULT '',
    is_favorite BOOLEAN DEFAULT FALSE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

-- Ensure all new columns exist on existing table instances
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS reference_images JSONB DEFAULT '[]'::jsonb;
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS folder_id TEXT DEFAULT '';
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS user_email TEXT;
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS aspect_ratio TEXT DEFAULT '9:16';
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS model_params JSONB DEFAULT '{}'::jsonb;
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS tags TEXT[] DEFAULT ARRAY[]::TEXT[];
ALTER TABLE public.saved_creatives ADD COLUMN IF NOT EXISTS is_favorite BOOLEAN DEFAULT FALSE;

-- 2. Create projects / folders table for asset management
CREATE TABLE IF NOT EXISTS public.projects (
    id TEXT PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id UUID,
    user_email TEXT,
    name TEXT NOT NULL,
    description TEXT DEFAULT '',
    color TEXT DEFAULT '#8d3624',
    icon TEXT DEFAULT 'folder',
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW()
);

-- 3. High-performance indexes
CREATE INDEX IF NOT EXISTS idx_saved_creatives_user ON public.saved_creatives(user_id);
CREATE INDEX IF NOT EXISTS idx_saved_creatives_email ON public.saved_creatives(user_email);
CREATE INDEX IF NOT EXISTS idx_saved_creatives_created ON public.saved_creatives(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_saved_creatives_folder ON public.saved_creatives(folder_id);
CREATE INDEX IF NOT EXISTS idx_saved_creatives_fav ON public.saved_creatives(is_favorite);

CREATE INDEX IF NOT EXISTS idx_projects_user ON public.projects(user_id);
CREATE INDEX IF NOT EXISTS idx_projects_email ON public.projects(user_email);
CREATE INDEX IF NOT EXISTS idx_projects_updated ON public.projects(updated_at DESC);

-- 4. Enable Row Level Security (RLS)
ALTER TABLE public.saved_creatives ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.projects ENABLE ROW LEVEL SECURITY;

-- 5. Permissive policies for full CRUD access
-- Service Role: Full access for server-side operations
DROP POLICY IF EXISTS "Allow service_role full access saved_creatives" ON public.saved_creatives;
CREATE POLICY "Allow service_role full access saved_creatives" ON public.saved_creatives
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow service_role full access projects" ON public.projects;
CREATE POLICY "Allow service_role full access projects" ON public.projects
    FOR ALL TO service_role USING (true) WITH CHECK (true);

-- Authenticated Users: Read and write access
DROP POLICY IF EXISTS "Allow authenticated full access saved_creatives" ON public.saved_creatives;
CREATE POLICY "Allow authenticated full access saved_creatives" ON public.saved_creatives
    FOR ALL TO authenticated USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow authenticated full access projects" ON public.projects;
CREATE POLICY "Allow authenticated full access projects" ON public.projects
    FOR ALL TO authenticated USING (true) WITH CHECK (true);

-- Anonymous Users: Read and write access (supports guest generations)
DROP POLICY IF EXISTS "Allow anon full access saved_creatives" ON public.saved_creatives;
CREATE POLICY "Allow anon full access saved_creatives" ON public.saved_creatives
    FOR ALL TO anon USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon full access projects" ON public.projects;
CREATE POLICY "Allow anon full access projects" ON public.projects
    FOR ALL TO anon USING (true) WITH CHECK (true);

-- 6. User profiles & credit balances
CREATE TABLE IF NOT EXISTS public.user_profiles (
    id TEXT PRIMARY KEY,
    email TEXT UNIQUE NOT NULL,
    display_name TEXT DEFAULT '',
    company TEXT DEFAULT '',
    brand_url TEXT DEFAULT '',
    avatar_url TEXT DEFAULT '',
    plan TEXT NOT NULL DEFAULT 'free',
    credits_total INTEGER NOT NULL DEFAULT 300,
    credits_used INTEGER NOT NULL DEFAULT 0,
    credits_remaining INTEGER NOT NULL DEFAULT 300,
    total_images INTEGER NOT NULL DEFAULT 0,
    total_videos INTEGER NOT NULL DEFAULT 0,
    created_at TIMESTAMPTZ DEFAULT NOW(),
    updated_at TIMESTAMPTZ DEFAULT NOW(),
    last_seen_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_profiles_email ON public.user_profiles(email);
CREATE INDEX IF NOT EXISTS idx_user_profiles_plan ON public.user_profiles(plan);

ALTER TABLE public.user_profiles ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow service_role full access user_profiles" ON public.user_profiles;
CREATE POLICY "Allow service_role full access user_profiles" ON public.user_profiles
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow authenticated full access user_profiles" ON public.user_profiles;
CREATE POLICY "Allow authenticated full access user_profiles" ON public.user_profiles
    FOR ALL TO authenticated USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon full access user_profiles" ON public.user_profiles;
CREATE POLICY "Allow anon full access user_profiles" ON public.user_profiles
    FOR ALL TO anon USING (true) WITH CHECK (true);

-- 7. Credit transactions ledger
CREATE TABLE IF NOT EXISTS public.credit_transactions (
    id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    user_id TEXT NOT NULL,
    user_email TEXT NOT NULL,
    action TEXT NOT NULL,
    amount INTEGER NOT NULL,
    balance_after INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'confirmed',
    model TEXT DEFAULT '',
    reference_id TEXT DEFAULT '',
    notes TEXT DEFAULT '',
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_credit_tx_user ON public.credit_transactions(user_id);
CREATE INDEX IF NOT EXISTS idx_credit_tx_email ON public.credit_transactions(user_email);
CREATE INDEX IF NOT EXISTS idx_credit_tx_created ON public.credit_transactions(created_at DESC);

ALTER TABLE public.credit_transactions ENABLE ROW LEVEL SECURITY;

DROP POLICY IF EXISTS "Allow service_role full access credit_transactions" ON public.credit_transactions;
CREATE POLICY "Allow service_role full access credit_transactions" ON public.credit_transactions
    FOR ALL TO service_role USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow authenticated full access credit_transactions" ON public.credit_transactions;
CREATE POLICY "Allow authenticated full access credit_transactions" ON public.credit_transactions
    FOR ALL TO authenticated USING (true) WITH CHECK (true);

DROP POLICY IF EXISTS "Allow anon full access credit_transactions" ON public.credit_transactions;
CREATE POLICY "Allow anon full access credit_transactions" ON public.credit_transactions
    FOR ALL TO anon USING (true) WITH CHECK (true);
