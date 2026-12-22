// PWA registration, versioned update handling, and install prompt utilities.

let deferredInstallPrompt = null;
let waitingWorker = null;
const listeners = new Set();

function notifyListeners(state) {
  listeners.forEach((cb) => {
    try {
      cb(state);
    } catch {
      // Ignore subscriber error
    }
  });
}

export function isStandaloneMode() {
  if (typeof window === 'undefined') return false;
  return (
    window.matchMedia?.('(display-mode: standalone)')?.matches ||
    window.navigator.standalone === true
  );
}

export function isIOSDevice() {
  if (typeof window === 'undefined') return false;
  return /iphone|ipad|ipod/i.test(window.navigator.userAgent || '');
}

export function initPWA() {
  if (typeof window === 'undefined') return;

  window.addEventListener('beforeinstallprompt', (e) => {
    e.preventDefault();
    deferredInstallPrompt = e;
    notifyListeners({
      canInstall: true,
      isInstalled: false,
      updateAvailable: Boolean(waitingWorker),
    });
  });

  window.addEventListener('appinstalled', () => {
    deferredInstallPrompt = null;
    notifyListeners({
      canInstall: false,
      isInstalled: true,
      updateAvailable: Boolean(waitingWorker),
    });
  });

  if ('serviceWorker' in navigator) {
    window.addEventListener('load', () => {
      navigator.serviceWorker
        .register('/service-worker.js')
        .then((reg) => {
          if (reg.waiting) {
            waitingWorker = reg.waiting;
            notifyListeners({
              canInstall: Boolean(deferredInstallPrompt),
              isInstalled: isStandaloneMode(),
              updateAvailable: true,
            });
          }

          reg.addEventListener('updatefound', () => {
            const installing = reg.installing;
            if (!installing) return;
            installing.addEventListener('statechange', () => {
              if (installing.state === 'installed' && navigator.serviceWorker.controller) {
                waitingWorker = installing;
                notifyListeners({
                  canInstall: Boolean(deferredInstallPrompt),
                  isInstalled: isStandaloneMode(),
                  updateAvailable: true,
                });
              }
            });
          });
        })
        .catch(() => {
          // SW registration is optional on unsupported contexts
        });

      let refreshing = false;
      navigator.serviceWorker.addEventListener('controllerchange', () => {
        if (refreshing) return;
        refreshing = true;
        window.location.reload();
      });
    });
  }
}

export function subscribePWAState(callback) {
  listeners.add(callback);
  callback({
    canInstall: Boolean(deferredInstallPrompt),
    isInstalled: isStandaloneMode(),
    updateAvailable: Boolean(waitingWorker),
  });
  return () => listeners.delete(callback);
}

export async function promptInstallApp() {
  if (!deferredInstallPrompt) return { outcome: 'unavailable' };
  deferredInstallPrompt.prompt();
  const choice = await deferredInstallPrompt.userChoice;
  deferredInstallPrompt = null;
  notifyListeners({
    canInstall: false,
    isInstalled: choice?.outcome === 'accepted' || isStandaloneMode(),
    updateAvailable: Boolean(waitingWorker),
  });
  return choice;
}

export function applyPWAUpdate() {
  if (waitingWorker) {
    waitingWorker.postMessage({ type: 'SKIP_WAITING' });
  }
}
