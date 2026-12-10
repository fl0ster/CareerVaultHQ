import {
  type FormEvent,
  type ReactNode,
  useEffect,
  useRef,
  useState,
} from "react";
import { Eye, EyeOff } from "lucide-react";
import OnboardingWizard from "../onboarding/OnboardingWizard.tsx";
import WizardFrame from "../onboarding/WizardFrame.tsx";
import { type AuthState, authApi } from "./api.ts";
import "../updates/updates.css";
import "./auth.css";

/**
 * Shows the app to a signed-in user, the sign-in screen otherwise. A new account goes through
 * the setup wizard first: creating the account is its first step, the rest (CV, details,
 * work history) follow until the user finishes it.
 */
export default function AuthGate({ children }: { children: ReactNode }) {
  const [state, setState] = useState<AuthState | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    authApi.state().then(setState, () => setFailed(true));
  }, []);

  if (failed) {
    return (
      <main className="auth auth-solo">
        <p className="error" role="alert">
          Could not reach the server. Reload the page to try again.
        </p>
      </main>
    );
  }
  if (state === null) return null;
  if (state.username === null)
    return <SignIn state={state} onSignedIn={setState} />;
  if (!state.onboarded)
    return (
      <OnboardingWizard
        onDone={() => setState({ ...state, onboarded: true })}
      />
    );
  return children;
}

function SignIn({
  state,
  onSignedIn,
}: {
  state: AuthState;
  onSignedIn: (s: AuthState) => void;
}) {
  // Self-hosted with no account yet, only creating it makes sense; managed, either.
  const [register, setRegister] = useState(state.setup);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [forgot, setForgot] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      onSignedIn(await authApi.signIn(register, username, password));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
      setBusy(false);
    }
  };

  const title = state.setup
    ? "Create your account"
    : register
      ? "Create an account"
      : "Welcome back";
  const lede = state.setup
    ? "This install has no account yet. The one you create now is the only one, and it keeps everyone else on your network out."
    : register
      ? "Set up your account to start organising your search."
      : null;

  const form = (
    <form className="auth-card" onSubmit={submit}>
      <header>
        <h1>{title}</h1>
        {lede && <p className="auth-note">{lede}</p>}
      </header>
      <label>
        Username
        <input
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          maxLength={64}
          required
          autoFocus
        />
      </label>
      <label>
        Password
        <span className="auth-password">
          <input
            type={showPassword ? "text" : "password"}
            autoComplete={register ? "new-password" : "current-password"}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            minLength={register ? 8 : undefined}
            maxLength={256}
            required
          />
          <button
            type="button"
            className="auth-reveal"
            onClick={() => setShowPassword(!showPassword)}
            aria-label={showPassword ? "Hide password" : "Show password"}
            aria-pressed={showPassword}
          >
            {showPassword ? <EyeOff size={16} /> : <Eye size={16} />}
          </button>
        </span>
        {register && <span className="auth-hint">At least 8 characters.</span>}
      </label>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button type="submit" className="auth-submit" disabled={busy}>
        {busy ? "One moment…" : register ? "Create account" : "Sign in"}
      </button>
      {!register && (
        <p className="auth-forgot">
          <button
            type="button"
            className="auth-link"
            onClick={() => setForgot(true)}
          >
            Forgot password?
          </button>
        </p>
      )}
      {forgot && (
        <ForgotPassword
          managed={state.signup}
          onClose={() => setForgot(false)}
        />
      )}
      {state.signup && (
        <p className="auth-switch">
          {register ? "Already have an account?" : "New to Pica?"}{" "}
          <button
            type="button"
            className="auth-link"
            onClick={() => setRegister(!register)}
          >
            {register ? "Sign in" : "Create an account"}
          </button>
        </p>
      )}
    </form>
  );

  // Creating the account is the setup wizard's first step; signing in shares its frame.
  return (
    <WizardFrame step={register ? "account" : "sign-in"}>{form}</WizardFrame>
  );
}

/**
 * How to get back in. Self-hosted: the server's reset-password command. Managed (anyone can sign
 * up): a placeholder until there is an email reset flow.
 */
function ForgotPassword({
  managed,
  onClose,
}: {
  managed: boolean;
  onClose: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);
  return (
    <dialog
      ref={ref}
      className="update-dialog"
      aria-labelledby="forgot-title"
      onClose={onClose}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      <h2 id="forgot-title">Forgot your password?</h2>
      {managed ? (
        <p>
          Resetting your password here is coming soon. Until then, contact
          support to get back into your account.
        </p>
      ) : (
        <>
          <p>
            On the machine running Pica, in the folder with your{" "}
            <code>docker-compose.yml</code>, run:
          </p>
          <p className="update-command">
            <code>
              docker compose exec careervaulthq python -m app.services.auth
              reset-password &lt;username&gt;
            </code>
          </p>
          <p className="update-note muted">
            It prints a new password and signs every browser out. Sign in with
            it.
          </p>
        </>
      )}
      <div className="update-buttons">
        <button type="button" className="primary" autoFocus onClick={onClose}>
          Got it
        </button>
      </div>
    </dialog>
  );
}
