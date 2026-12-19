-- Helper SQL for Supabase Auth role assignment in Postgres.
-- IMPORTANT: Always store authorization roles in raw_app_meta_data (app_metadata),
-- NEVER in raw_user_meta_data (user_metadata), which is user-editable.

-- 1. Promote an existing Supabase Auth user to Admin:
-- Replace 'admin@example.com' with your admin user's email.
UPDATE auth.users
SET raw_app_meta_data = COALESCE(raw_app_meta_data, '{}'::jsonb) || '{"role": "admin"}'::jsonb
WHERE email = 'admin@example.com';

-- 2. Mark an existing Supabase Auth user as a Student (and optionally bind student_id):
-- Replace 'student@example.com' and '1050123456' with the student's details.
UPDATE auth.users
SET raw_app_meta_data = COALESCE(raw_app_meta_data, '{}'::jsonb) || '{"role": "student", "student_id": "1050123456"}'::jsonb
WHERE email = 'student@example.com';
