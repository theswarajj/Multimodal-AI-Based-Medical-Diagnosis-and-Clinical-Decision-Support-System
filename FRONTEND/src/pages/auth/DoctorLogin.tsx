import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { z } from 'zod';
import { AnimatePresence, motion } from 'framer-motion';
import { toast } from 'sonner';
import { AuthLayout, type AuthShowcaseConfig } from '../../components/layout/AuthLayout';
import { Input } from '../../components/ui/Input';
import { Button } from '../../components/ui/Button';
import { StatusChip } from '../../components/ui/StatusChip';
import { Spatial3DCard } from '../../components/ui/LuxuryPrimitives';
import { useAuth } from '../../context/AuthContext';
import { apiClient, ApiError } from '../../api/client';
import { Activity, Clock, ArrowRight, KeyRound, MessageSquarePlus, Pill, Sparkles } from 'lucide-react';

const DOCTOR_SHOWCASE: AuthShowcaseConfig = {
  badge: 'Multimodal Clinical AI Workbench',
  statusLabel: 'LOCAL ENGINE READY',
  headline: 'AI-Assisted Diagnostics & Doctor-Reviewed Decisions.',
  description:
    'Review CheXpert, BraTS MRI, and HAM10000 scans with calibrated XAI heatmaps, INN active-ingredient verification, and signed multi-page clinical dossiers.',
  tiles: [
    {
      icon: Activity,
      title: 'Multi-Scale XAI',
      subtitle: 'Grad-CAM++ & LayerCAM plates.',
      accent: 'cardinal',
    },
    {
      icon: Pill,
      title: 'INN Drug Guard',
      subtitle: 'Allergy, eGFR & potassium checks.',
      accent: 'teal',
    },
    {
      icon: MessageSquarePlus,
      title: 'Doctor Loop',
      subtitle: 'Suggest edits & regenerate plans.',
      accent: 'amber',
    },
  ],
};

const preloadDoctorWorkspace = () => {
  void import('../doctor/DoctorDashboard');
};

const loginSchema = z.object({
  reg_number: z.string().min(3, 'Registration number is required'),
  password: z.string().min(1, 'Password is required'),
});

type LoginFormData = z.infer<typeof loginSchema>;

export const DoctorLogin: React.FC = () => {
  const navigate = useNavigate();
  const { loginDoctor, triggerLoginIntro } = useAuth();
  const [isLoading, setIsLoading] = useState(false);
  const [pendingInfo, setPendingInfo] = useState<{
    status: string;
    message: string;
    reg_number?: string;
    full_name?: string;
    status_reason?: string;
  } | null>(null);

  // Forgot password modal state
  const [showForgotModal, setShowForgotModal] = useState(false);
  const [forgotReg, setForgotReg] = useState('');
  const [forgotDob, setForgotDob] = useState('');
  const [forgotLoading, setForgotLoading] = useState(false);

  const {
    register,
    handleSubmit,
    setValue,
    formState: { errors },
  } = useForm<LoginFormData>({
    resolver: zodResolver(loginSchema),
  });

  const onSubmit = async (data: LoginFormData) => {
    setIsLoading(true);
    setPendingInfo(null);
    try {
      const res = await loginDoctor(data.reg_number, data.password);
      if (res.status === 'success') {
        const docName = res.user?.full_name || 'Doctor';
        // Launch root-level 7s intro and navigate immediately underneath so exit crossfades straight onto loaded dashboard
        triggerLoginIntro(docName, 'doctor');
        if (res.must_change_password) {
          navigate('/change-temp-password', { state: { reg_number: data.reg_number }, replace: true });
        } else {
          navigate('/doctor/dashboard', { replace: true });
        }
      } else if (res.status === 'pending_review' || res.status === 'needs_info' || res.status === 'rejected') {
        setPendingInfo(res);
      }
    } catch (err) {
      if (err instanceof ApiError) {
        toast.error(err.message);
      } else {
        toast.error('Could not authenticate. Verify credentials and try again.');
      }
    } finally {
      setIsLoading(false);
    }
  };

  const handleForgotPassword = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!forgotReg || !forgotDob) {
      toast.error('Both Registration Number and Date of Birth are required');
      return;
    }
    setForgotLoading(true);
    try {
      const res = await apiClient<{ message: string }>('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ reg_number: forgotReg, dob: forgotDob }),
      });
      toast.success(res.message);
      setShowForgotModal(false);
    } catch (err: any) {
      toast.error(err.message || 'Could not submit password reset request');
    } finally {
      setForgotLoading(false);
    }
  };

  const fillDemoDoctor = (reg: string, pass: string, docTitle: string) => {
    preloadDoctorWorkspace();
    setValue('reg_number', reg);
    setValue('password', pass);
    toast.success(`${docTitle} credentials loaded`);
  };

  return (
    <AuthLayout
      title="Doctor sign in"
      subtitle="Access patient diagnostics, multimodal scans, and AI clinical summaries."
      showcase={DOCTOR_SHOWCASE}
    >
      {pendingInfo ? (
        <div className="flex flex-col gap-4 py-2">
          <div className="flex items-center justify-between pb-3 border-b border-hairline">
            <span className="text-sm font-medium text-graphite">Application Status</span>
            <StatusChip status={pendingInfo.status} />
          </div>

          <div className="bg-snow rounded-[8px] p-4 border border-hairline">
            <div className="flex items-start gap-3">
              <Clock className="w-5 h-5 text-cardinal shrink-0 mt-0.5" />
              <div>
                <h4 className="text-sm font-semibold text-graphite">
                  {pendingInfo.full_name || 'Doctor applicant'}
                </h4>
                <p className="text-xs text-graphite-muted mt-1 leading-relaxed">
                  {pendingInfo.status_reason || pendingInfo.message}
                </p>
              </div>
            </div>
          </div>

          <div className="flex flex-col gap-2 pt-2">
            <Link to={`/application-status?reg=${pendingInfo.reg_number}`}>
              <Button variant="primary" size="md" className="w-full">
                View live review timeline
              </Button>
            </Link>
            <Button
              variant="secondary"
              size="md"
              className="w-full"
              onClick={() => setPendingInfo(null)}
            >
              Back to login
            </Button>
          </div>
        </div>
      ) : (
        <form onSubmit={handleSubmit(onSubmit)} onFocus={preloadDoctorWorkspace} className="space-y-4">
          <Input
            label="Medical council registration number"
            placeholder="e.g. MC-2015-88412"
            autoComplete="username"
            {...register('reg_number')}
            error={errors.reg_number?.message}
          />

          <div>
            <Input
              label="Password"
              type="password"
              placeholder="••••••••••••"
              autoComplete="current-password"
              {...register('password')}
              error={errors.password?.message}
            />
            <div className="flex justify-end mt-1.5">
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => setShowForgotModal(true)}
                className="!h-7 !px-2.5 text-xs"
              >
                <KeyRound className="w-3 h-3 mr-1 text-cardinal" />
                Forgot password?
              </Button>
            </div>
          </div>

          <Button type="submit" variant="premium" size="lg" className="w-full mt-2" isLoading={isLoading}>
            <span>Sign in to clinical portal</span>
            <ArrowRight className="w-4 h-4 ml-2" />
          </Button>

          {/* Quick Demo Credentials in Porcelain 3D Cards */}
          <div className="pt-4 border-t border-hairline mt-4">
            <div className="flex items-center gap-1.5 text-xs text-graphite-muted mb-2.5 font-semibold">
              <Sparkles className="w-3.5 h-3.5 text-cardinal" />
              <span>Quick physician presets (click to fill):</span>
            </div>
            <div className="grid grid-cols-2 gap-3 text-xs">
              <Spatial3DCard maxTilt={8} accentColor="teal" innerClassName="!rounded-[12px]">
                <button
                  type="button"
                  onClick={() => fillDemoDoctor('MC-2015-88412', 'DoctorSecure#1', 'Dr. Aris Thorne')}
                  className="w-full p-3 text-left rounded-[12px] focus:outline-none focus-visible:ring-2 focus-visible:ring-cardinal/50"
                >
                  <div className="font-bold text-graphite">Dr. Aris Thorne</div>
                  <div className="text-[10.5px] text-[#15803D] font-semibold mt-0.5">✓ Approved clinician</div>
                </button>
              </Spatial3DCard>
              <Spatial3DCard maxTilt={8} accentColor="slate" innerClassName="!rounded-[12px]">
                <button
                  type="button"
                  onClick={() => fillDemoDoctor('MC-2021-49102', 'DoctorSecure#2', 'Dr. Elena Rostova')}
                  className="w-full p-3 text-left rounded-[12px] focus:outline-none focus-visible:ring-2 focus-visible:ring-cardinal/50"
                >
                  <div className="font-bold text-graphite">Dr. Elena Rostova</div>
                  <div className="text-[10.5px] text-blue-600 font-semibold mt-0.5">Pending review demo</div>
                </button>
              </Spatial3DCard>
            </div>
          </div>

          <div className="pt-3 text-center text-xs text-graphite-muted flex flex-wrap items-center justify-center gap-2">
            <span>New doctor practicing in this facility?</span>
            <Link to="/register">
              <Button type="button" variant="outline" size="sm" className="!h-7 !px-3">
                Submit registration
              </Button>
            </Link>
          </div>
        </form>
      )}

      {/* Forgot Password Modal */}
      <AnimatePresence>
        {showForgotModal && (
          <motion.div
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/35 backdrop-blur-sm p-4"
          >
            <motion.div
              initial={{ opacity: 0, scale: 0.96, y: 10 }}
              animate={{ opacity: 1, scale: 1, y: 0 }}
              exit={{ opacity: 0, scale: 0.96, y: 10 }}
              transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
              className="w-full max-w-md glass-panel rounded-[16px] p-6 shadow-[0_28px_60px_-14px_rgba(15,23,42,0.3)]"
            >
              <div className="flex items-start gap-3 mb-4">
                <div className="w-9 h-9 rounded-full bg-blush flex items-center justify-center text-cardinal shrink-0">
                  <KeyRound className="w-4 h-4" />
                </div>
                <div>
                  <h3 className="text-base font-semibold text-graphite">Request password reset</h3>
                  <p className="text-xs text-graphite-muted mt-1 leading-relaxed">
                    Provide your registered council number and date of birth. The administrator will verify and issue a temporary one-time password.
                  </p>
                </div>
              </div>

              <form onSubmit={handleForgotPassword} className="space-y-3">
                <Input
                  label="Registration number"
                  placeholder="e.g. MC-2015-88412"
                  value={forgotReg}
                  onChange={(e) => setForgotReg(e.target.value)}
                  required
                />
                <Input
                  label="Date of birth"
                  type="date"
                  value={forgotDob}
                  onChange={(e) => setForgotDob(e.target.value)}
                  required
                />

                <div className="flex items-center justify-end gap-2 pt-4 border-t border-hairline">
                  <Button
                    type="button"
                    variant="ghost"
                    size="sm"
                    onClick={() => setShowForgotModal(false)}
                  >
                    Cancel
                  </Button>
                  <Button type="submit" variant="primary" size="sm" isLoading={forgotLoading}>
                    Submit reset request
                  </Button>
                </div>
              </form>
            </motion.div>
          </motion.div>
        )}
      </AnimatePresence>
    </AuthLayout>
  );
};
