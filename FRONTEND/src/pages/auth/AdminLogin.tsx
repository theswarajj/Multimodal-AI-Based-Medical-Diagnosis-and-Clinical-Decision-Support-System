import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { toast } from 'sonner';
import { AuthLayout, type AuthShowcaseConfig } from '../../components/layout/AuthLayout';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { Spatial3DCard } from '../../components/ui/LuxuryPrimitives';
import { useAuth } from '../../context/AuthContext';
import { ApiError } from '../../api/client';
import { ArrowRight, Building2, Cpu, FileLock2, ShieldCheck, Sparkles } from 'lucide-react';

const ADMIN_SHOWCASE: AuthShowcaseConfig = {
  badge: 'Security & Governance Control Plane',
  statusLabel: 'AUDIT CHAIN VERIFIED',
  headline: 'Credentialing, Hospital Branding & System Oversight.',
  description:
    'Verify doctor registrations, customize PDF hospital letterheads & watermarks, inspect tamper-evident SHA-256 logs, and benchmark local MedGemma diagnostics.',
  tiles: [
    {
      icon: FileLock2,
      title: 'SHA-256 Logs',
      subtitle: 'Immutable audit & export chain.',
      accent: 'teal',
    },
    {
      icon: Building2,
      title: 'Crest & PDF',
      subtitle: 'Dynamic logo & watermark opacity.',
      accent: 'cardinal',
    },
    {
      icon: Cpu,
      title: 'Local MedGemma',
      subtitle: 'On-premise LLM telemetry tests.',
      accent: 'amber',
    },
  ],
};

const preloadAdminOverview = () => {
  void import('../admin/AdminOverview');
};

const adminLoginSchema = z.object({
  email: z.string().email('Please enter a valid administrator email'),
  password: z.string().min(1, 'Password is required'),
});

type AdminLoginFormData = z.infer<typeof adminLoginSchema>;

export const AdminLogin: React.FC = () => {
  const navigate = useNavigate();
  const { loginAdmin, triggerLoginIntro } = useAuth();
  const [isLoading, setIsLoading] = useState(false);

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
        const admName = res.user?.full_name || 'Administrator';
        triggerLoginIntro(admName, 'admin');
        navigate('/admin/overview', { replace: true });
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
    preloadAdminOverview();
    setValue('email', 'admin@clinicallens.local');
    setValue('password', 'AdminSecure#2026');
    toast.success('Admin email & password pre-filled!');
  };

  return (
    <AuthLayout
      title="Administrator sign in"
      subtitle="Security center, doctor credentialing, and system monitoring."
      isAdmin={true}
      showcase={ADMIN_SHOWCASE}
    >
      <Spatial3DCard maxTilt={5} accentColor="cardinal" className="!h-auto mb-5" innerClassName="!rounded-[12px] p-3.5 !bg-gradient-to-r !from-[#FFF6F7] !via-white !to-white">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-[9px] bg-blush border border-red-200/70 flex items-center justify-center shrink-0">
            <ShieldCheck className="w-4 h-4 text-cardinal" />
          </div>
          <div className="text-xs text-graphite-muted leading-tight">
            <span className="font-bold text-graphite block">Direct Administrator Access</span>
            Sign in with your administrator email and password.
          </div>
        </div>
      </Spatial3DCard>

      <form onSubmit={handleSubmit(onSubmit)} onFocus={preloadAdminOverview} className="space-y-4">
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

        <Button type="submit" variant="premium" size="lg" className="w-full mt-2" isLoading={isLoading}>
          <span>Sign in to admin portal</span>
          <ArrowRight className="w-4 h-4 ml-2" />
        </Button>

        {/* Demo pre-fill helper */}
        <div className="pt-3 border-t border-hairline mt-3 flex justify-center">
          <Button type="button" variant="outline" size="sm" onClick={prefillAdmin}>
            <Sparkles className="w-3.5 h-3.5 mr-1.5 text-cardinal" />
            Pre-fill admin email &amp; password
          </Button>
        </div>
      </form>
    </AuthLayout>
  );
};
