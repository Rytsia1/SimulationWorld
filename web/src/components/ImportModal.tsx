import { useRef, useState } from 'react';
import { CloseIcon, UploadAtlasIcon } from './Icons';

interface ImportModalProps {
  open: boolean;
  loadingFile: string | null;
  errorMessage: string | null;
  onImportFile: (file: File) => void;
  onGenerateMock: (seed: number) => void;
  onClose: () => void;
}

export function ImportModal({
  open,
  loadingFile,
  errorMessage,
  onImportFile,
  onGenerateMock,
  onClose,
}: ImportModalProps) {
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [seedInput, setSeedInput] = useState('1042');
  const [dragOver, setDragOver] = useState(false);

  if (!open) return null;

  const handleFiles = (files: FileList | null) => {
    if (files && files[0]) {
      onImportFile(files[0]);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="import-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="w-full max-w-lg rounded-md border p-5 shadow-2xl"
        style={{
          backgroundColor: 'var(--bg-panel)',
          borderColor: 'var(--border-strong)',
          color: 'var(--text-primary)',
        }}
      >
        <div className="flex items-start justify-between gap-3">
          <div>
            <h2 id="import-modal-title" className="font-atlas text-base font-bold">
              Load Simulation Chronicle
            </h2>
            <p className="mt-0.5 text-xs" style={{ color: 'var(--text-secondary)' }}>
              Import a SimWorld SQLite (.db) database via sql.js, a web JSON bundle, or an events JSONL log.
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close import dialog"
            className="rounded p-1.5 hover:bg-black/15"
            style={{ color: 'var(--text-secondary)' }}
          >
            <CloseIcon className="h-4 w-4" />
          </button>
        </div>

        {/* Dropzone */}
        <div
          onDragOver={(e) => {
            e.preventDefault();
            setDragOver(true);
          }}
          onDragLeave={() => setDragOver(false)}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            handleFiles(e.dataTransfer.files);
          }}
          className="mt-4 flex flex-col items-center justify-center rounded border-2 border-dashed px-4 py-8 text-center transition-colors"
          style={{
            borderColor: dragOver ? 'var(--accent-gold)' : 'var(--border-strong)',
            backgroundColor: 'var(--bg-elevated)',
          }}
        >
          <UploadAtlasIcon className="h-8 w-8" style={{ color: 'var(--accent-gold)' }} />
          <p className="mt-2 text-sm font-semibold">
            {loadingFile ? `Reading ${loadingFile}...` : 'Drop a .db, .json, or .jsonl file here'}
          </p>
          <p className="mt-1 text-xs" style={{ color: 'var(--text-secondary)' }}>
            Example: output/sim_seed42_10000y.db or output/sim_seed42_10000y_web.json
          </p>
          <input
            ref={inputRef}
            type="file"
            accept=".db,.sqlite,.sqlite3,.json,.jsonl"
            className="hidden"
            onChange={(e) => handleFiles(e.target.files)}
          />
          <button
            type="button"
            disabled={Boolean(loadingFile)}
            onClick={() => inputRef.current?.click()}
            className="mt-4 h-9 rounded px-4 text-xs font-semibold"
            style={{
              backgroundColor: 'var(--accent-gold)',
              color: '#120e07',
            }}
          >
            Choose File from Disk
          </button>
        </div>

        {errorMessage && (
          <div
            role="alert"
            className="mt-3 rounded border p-3 text-xs"
            style={{
              borderColor: 'var(--accent-crimson)',
              backgroundColor: 'rgba(224, 79, 71, 0.12)',
              color: 'var(--text-primary)',
            }}
          >
            <strong>Import failed:</strong> {errorMessage}
          </div>
        )}

        {/* Built-in 1,000-Year Mock Generator */}
        <div
          className="mt-4 flex flex-wrap items-end justify-between gap-3 border-t pt-4"
          style={{ borderColor: 'var(--border-subtle)' }}
        >
          <div>
            <label htmlFor="mock-seed" className="block text-xs font-semibold">
              Built-in 1,000-Year Mock World Seed
            </label>
            <input
              id="mock-seed"
              type="number"
              value={seedInput}
              onChange={(e) => setSeedInput(e.target.value)}
              className="mt-1 h-9 w-32 rounded border px-2.5 text-xs tabular-nums"
              style={{
                backgroundColor: 'var(--bg-elevated)',
                borderColor: 'var(--border-subtle)',
                color: 'var(--text-primary)',
              }}
            />
          </div>
          <button
            type="button"
            onClick={() => {
              const parsed = Number.parseInt(seedInput, 10);
              onGenerateMock(Number.isFinite(parsed) ? parsed : 1042);
              onClose();
            }}
            className="h-9 rounded border px-3.5 text-xs font-semibold hover:bg-black/15"
            style={{
              borderColor: 'var(--border-strong)',
              color: 'var(--text-primary)',
            }}
          >
            Generate 1,000-Year Mock World
          </button>
        </div>
      </div>
    </div>
  );
}
