import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { toast } from 'sonner';
import { AuthLayout } from '../../components/layout/AuthLayout';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { LoginIntroOverlay } from '../../components/ui/LoginIntroOverlay';
import { useAuth } from '../../context/AuthContext';
import { ApiError } from '../../api/client';
import { ShieldCheck, Sparkles } from 'lucide-react';

const adminLoginSchema = z.object({
  email: z.string().email('Please enter a valid administrator email'),
  password: z.string().min(1, 'Password is required'),
});

type AdminLoginFormData = z.infer<typeof adminLoginSchema>;

export const AdminLogin: React.FC = () => {
  const navigate = useNavigate();
  const { loginAdmin } = useAuth();
  const [isLoading, setIsLoading] = useState(false);
  const [introAdminName, setIntroAdminName] = useState<string | null>(null);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<AdminLoginFormData>({
    resolver: zodResolver(adminLoginSchema),
    defaultValues: {
      email: 'admin@clinicallens.local',
    },
  });

  const onSubmit = async (data: AdminLoginFormData) => {
    setIsLoading(true);
    try {
      const res = await loginAdmin(data.email.trim(), data.password);
      if (res.status === 'success') {
        toast.success('Administrator signed in successfully');
        setIntroAdminName(res.user?.full_name || 'Administrator');
      }
    } catch (err) {
      if (err instanceof ApiError) {
        const msg =
          typeof err.message === 'string' && err.message && err.message !== '[object Object]'
            ? err.message
            : 'Administrator login failed — please verify backend server is restarted on port 8000';
        toast.error(msg, { duration: 6000 });
      } else {
        toast.error('Cannot reach backend API or invalid credentials');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const prefillAdmin = () => {
    setValue('email', 'admin@clinicallens.local');
    setValue('password', 'AdminSecure#2026');
    toast.success('Admin email & password pre-filled!');
  };

  return (
    <AuthLayout
      title="Administrator sign in"
      subtitle="Security center, doctor credentialing, and system monitoring."
      isAdmin={true}
    >
      <div className="mb-5 p-3 rounded-[8px] bg-snow border border-hairline flex items-center gap-3">
        <ShieldCheck className="w-5 h-5 text-cardinal shrink-0" />
        <div className="text-xs text-graphite-muted leading-tight">
          <span className="font-semibold text-graphite block">Direct Administrator Access</span>
          Sign in with your administrator email and password.
        </div>
      </div>

      <form onSubmit={handleSubmit(onSubmit)} className="space-y-4">
        <Input
          label="Administrator email"
          type="email"
          placeholder="admin@clinicallens.local"
          autoComplete="email"
          {...register('email')}
          error={errors.email?.message}
        />

        <Input
          label="Password"
          type="password"
          placeholder="••••••••••••"
          autoComplete="current-password"
          {...register('password')}
          error={errors.password?.message}
        />

        <Button type="submit" variant="primary" size="lg" className="w-full mt-2" isLoading={isLoading}>
          Sign in to admin portal
        </Button>

        {/* Demo pre-fill helper */}
        <div className="pt-3 border-t border-hairline mt-3 text-center">
          <button
            type="button"
            onClick={prefillAdmin}
            className="pill-btn px-3.5 py-1.5 text-xs inline-flex items-center gap-1.5"
          >
            <Sparkles className="w-3.5 h-3.5 text-cardinal" />
            <span>Pre-fill admin email &amp; password</span>
          </button>
        </div>
      </form>

      {/* Cinematic Login Intro Overlay */}
      {introAdminName && (
        <LoginIntroOverlay
          name={introAdminName}
          role="admin"
          onComplete={() => {
            navigate('/admin/overview');
          }}
        />
      )}
    </AuthLayout>
  );
};
