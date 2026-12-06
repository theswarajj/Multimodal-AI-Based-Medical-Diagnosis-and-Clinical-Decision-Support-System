import React from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Button } from './Button';
import { TelemetryRing } from './LuxuryPrimitives';
import { ShieldAlert } from 'lucide-react';

interface IdleTimerModalProps {
  isOpen: boolean;
  remainingSeconds: number;
  onExtend: () => void;
  onLogout: () => void;
}

export const IdleTimerModal: React.FC<IdleTimerModalProps> = ({
  isOpen,
  remainingSeconds,
  onExtend,
  onLogout,
}) => {
  const minutes = Math.floor(remainingSeconds / 60);
  const seconds = remainingSeconds % 60;
  const timeStr = `${minutes}:${seconds < 10 ? '0' : ''}${seconds}`;
  const pct = Math.max(0, Math.min(100, Math.round((remainingSeconds / 120) * 100)));

  return (
    <AnimatePresence>
      {isOpen && (
        <motion.div
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/35 backdrop-blur-sm p-4"
        >
          <motion.div
            role="alertdialog"
            aria-modal="true"
            aria-labelledby="idle-modal-title"
            initial={{ opacity: 0, scale: 0.96, y: 10 }}
            animate={{ opacity: 1, scale: 1, y: 0 }}
            exit={{ opacity: 0, scale: 0.96, y: 10 }}
            transition={{ duration: 0.2, ease: [0.16, 1, 0.3, 1] }}
            className="w-full max-w-md glass-panel rounded-[16px] p-6 shadow-[0_28px_70px_-14px_rgba(15,23,42,0.3)]"
          >
            <div className="flex items-start gap-4">
              <div className="w-10 h-10 rounded-full bg-blush border border-red-200/70 flex items-center justify-center text-cardinal shrink-0">
                <ShieldAlert className="w-5 h-5" />
              </div>
              <div className="flex-1 min-w-0">
                <h3 id="idle-modal-title" className="text-base font-bold font-heading text-graphite">
                  Session idle warning
                </h3>
                <p className="text-sm text-graphite-muted mt-1.5 leading-relaxed">
                  To protect local patient confidentiality, your session will lock automatically in{' '}
                  <span className="font-bold text-cardinal tabular-nums">{timeStr}</span>.
                </p>
              </div>
              <TelemetryRing
                percent={pct}
                size={48}
                strokeWidth={4.5}
                color="#C8102E"
                label={timeStr}
              />
            </div>

            <div className="flex items-center justify-end gap-3 mt-6 pt-4 border-t border-hairline">
              <Button variant="ghost" size="sm" onClick={onLogout}>
                Log out now
              </Button>
              <Button variant="primary" size="sm" onClick={onExtend}>
                Extend session
              </Button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
};
