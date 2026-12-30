import { useEffect, useState } from "react";
import {
  Link,
  Navigate,
  NavLink,
  Route,
  Routes,
  useLocation,
  useNavigate,
} from "react-router-dom";
import { apiRequest } from "./api.js";
import { useAuth } from "./AuthContext.jsx";

function ProtectedRoute({ children }) {
  const { loading, user } = useAuth();
  const location = useLocation();

  if (loading) return <div className="page-loading">Checking your session…</div>;
  if (!user) return <Navigate to="/login" replace state={{ from: location }} />;
  return children;
}

function AppLayout() {
  const { user, signOut } = useAuth();

  return (
    <div className="app-shell">
      <header className="topbar">
        <Link className="brand" to="/" aria-label="Linklet home">
          <span className="brand-mark">l</span>
          <span>linklet<span className="brand-dot">.</span></span>
        </Link>
        <nav className="main-nav" aria-label="Main navigation">
          <NavLink to="/" end>Home</NavLink>
          {user ? (
            <>
              <NavLink to="/shorten">Shorten a link</NavLink>
              <NavLink to="/profile">Profile</NavLink>
              <NavLink to="/change-password">Change password</NavLink>
              <button className="nav-logout" type="button" onClick={signOut}>
                Sign out
              </button>
            </>
          ) : (
            <>
              <NavLink to="/login">Log in</NavLink>
              <Link className="nav-signup" to="/register">Create account</Link>
            </>
          )}
        </nav>
      </header>

      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/register" element={user ? <Navigate to="/login" replace /> : <RegisterPage />} />
        <Route path="/login" element={user ? <Navigate to="/profile" replace /> : <LoginPage />} />
        <Route
          path="/profile"
          element={<ProtectedRoute><ProfilePage /></ProtectedRoute>}
        />
        <Route
          path="/change-password"
          element={<ProtectedRoute><ChangePasswordPage /></ProtectedRoute>}
        />
        <Route
          path="/shorten"
          element={<ProtectedRoute><ShortenPage /></ProtectedRoute>}
        />
        <Route path="*" element={<NotFoundPage />} />
      </Routes>

      <footer className="site-footer">
        <span>LINKLET<span className="brand-dot">.</span> SIMPLE LINKS, LESS CLUTTER</span>
        <span>A tidy little tool for sharing.</span>
      </footer>
    </div>
  );
}

function HomePage() {
  const { user } = useAuth();
  return (
    <main>
      <section className="hero">
        <div className="hero-copy">
          <p className="eyebrow"><span /> A SIMPLE URL SHORTENER</p>
          <h1>Make long links<br /><em>feel lighter.</em></h1>
          <p className="hero-description">
            Turn a long address into a neat link that’s easy to share, save, and remember.
          </p>
          <div className="hero-actions">
            <Link className="button button-primary" to={user ? "/shorten" : "/register"}>
              {user ? "Shorten a link" : "Get started"} <span aria-hidden="true">→</span>
            </Link>
            {!user && <Link className="button button-quiet" to="/login">I have an account</Link>}
          </div>
          <div className="hero-footnote"><span>✳</span> Clean, quick, and made for sharing.</div>
        </div>

        <div className="hero-art" aria-label="Illustration of a long link becoming a short link">
          <div className="art-orbit orbit-one" />
          <div className="art-orbit orbit-two" />
          <div className="link-paper paper-back"><span>https://site.com/articles/...</span></div>
          <div className="link-paper paper-front">
            <span className="paper-label">YOUR SHORT LINK</span>
            <strong>lnk.lt/a7Kp2Q</strong>
            <span className="paper-arrow">↗</span>
          </div>
          <span className="art-spark spark-one">✳</span>
          <span className="art-spark spark-two">✦</span>
        </div>
      </section>

      <section className="feature-strip" aria-label="About Linklet">
        <article>
          <span className="feature-number">01</span>
          <div><h2>Easy to share</h2><p>Short links fit nicely wherever you post them.</p></div>
        </article>
        <article>
          <span className="feature-number">02</span>
          <div><h2>Quick redirects</h2><p>Visitors head straight to the original destination.</p></div>
        </article>
        <article>
          <span className="feature-number">03</span>
          <div><h2>Simple by design</h2><p>Sign in to make a link and manage your profile.</p></div>
        </article>
      </section>
    </main>
  );
}

function RegisterPage() {
  const navigate = useNavigate();
  const [form, setForm] = useState({
    username: "",
    email: "",
    first_name: "",
    last_name: "",
    password: "",
    password_confirm: "",
  });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await apiRequest("/api/auth/register/", {
        method: "POST",
        body: form,
        authenticated: false,
      });
      navigate("/login", {
        replace: true,
        state: { message: "Account created. Sign in to continue." },
      });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  return (
    <AuthPageShell
      label="CREATE YOUR ACCOUNT"
      title="A little less link clutter."
      subtitle="Join in and start making tidy links."
      alternate={<p>Already have an account? <Link to="/login">Log in</Link></p>}
    >
      <form className="form-stack" onSubmit={submit}>
        <div className="form-row">
          <TextField label="First name" autoComplete="given-name" value={form.first_name} onChange={(v) => update("first_name", v)} required />
          <TextField label="Last name" autoComplete="family-name" value={form.last_name} onChange={(v) => update("last_name", v)} required />
        </div>
        <TextField label="Username" autoComplete="username" value={form.username} onChange={(v) => update("username", v)} required />
        <TextField label="Email" type="email" autoComplete="email" value={form.email} onChange={(v) => update("email", v)} required />
        <TextField label="Password" type="password" autoComplete="new-password" value={form.password} onChange={(v) => update("password", v)} required />
        <TextField label="Confirm password" type="password" autoComplete="new-password" value={form.password_confirm} onChange={(v) => update("password_confirm", v)} required />
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button button-primary form-submit" type="submit" disabled={busy}>
          {busy ? "Creating account…" : "Create account"} <span aria-hidden="true">→</span>
        </button>
      </form>
    </AuthPageShell>
  );
}

function LoginPage() {
  const navigate = useNavigate();
  const location = useLocation();
  const { signIn } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const message = location.state?.message;

  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await signIn({ username, password });
      navigate("/profile", { replace: true });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthPageShell
      label="WELCOME BACK"
      title="Good to see you again."
      subtitle="Sign in to create and manage your links."
      alternate={<p>New to Linklet? <Link to="/register">Create an account</Link></p>}
    >
      {message && <p className="form-success" role="status">{message}</p>}
      <form className="form-stack" onSubmit={submit}>
        <TextField label="Username" autoComplete="username" value={username} onChange={setUsername} required />
        <TextField label="Password" type="password" autoComplete="current-password" value={password} onChange={setPassword} required />
        {error && <p className="form-error" role="alert">{error}</p>}
        <button className="button button-primary form-submit" type="submit" disabled={busy}>
          {busy ? "Signing in…" : "Sign in"} <span aria-hidden="true">→</span>
        </button>
      </form>
    </AuthPageShell>
  );
}

function ProfilePage() {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({
    username: user?.username || "",
    first_name: user?.first_name || "",
    last_name: user?.last_name || "",
  });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    setForm({
      username: user?.username || "",
      first_name: user?.first_name || "",
      last_name: user?.last_name || "",
    });
  }, [user]);

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      const data = await apiRequest("/api/auth/profile/", {
        method: "PATCH",
        body: form,
      });
      setUser(data.user);
      setMessage("Your profile has been updated.");
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="content-page">
      <PageHeading eyebrow="YOUR ACCOUNT" title="Profile details" description="Keep your account information up to date." />
      <section className="content-card profile-card">
        <div className="profile-actions">
          <Link className="text-link" to="/change-password">Change password →</Link>
        </div>
        <form className="form-stack" onSubmit={submit}>
          <TextField label="Username" autoComplete="username" value={form.username} onChange={(v) => update("username", v)} required />
          <TextField label="Email" type="email" value={user?.email || ""} onChange={() => {}} readOnly />
          <p className="field-note">Email address can’t be changed here.</p>
          <div className="form-row">
            <TextField label="First name" autoComplete="given-name" value={form.first_name} onChange={(v) => update("first_name", v)} required />
            <TextField label="Last name" autoComplete="family-name" value={form.last_name} onChange={(v) => update("last_name", v)} required />
          </div>
          {message && <p className="form-success" role="status">{message}</p>}
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="button button-primary form-submit" type="submit" disabled={busy}>
            {busy ? "Saving profile…" : "Save changes"} <span aria-hidden="true">→</span>
          </button>
        </form>
      </section>
    </main>
  );
}

function ChangePasswordPage() {
  const [form, setForm] = useState({
    old_password: "",
    password: "",
    password_confirm: "",
  });
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  function update(field, value) {
    setForm((current) => ({ ...current, [field]: value }));
  }

  async function submit(event) {
    event.preventDefault();
    setError("");
    setMessage("");
    setBusy(true);
    try {
      const data = await apiRequest("/api/auth/change-password/", {
        method: "POST",
        body: form,
      });
      setMessage(data.detail || "Your password has been changed.");
      setForm({
        old_password: "",
        password: "",
        password_confirm: "",
      });
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="content-page">
      <PageHeading
        eyebrow="ACCOUNT SECURITY"
        title="Change your password"
        description="Confirm your current password, then choose a new one."
      />
      <section className="content-card profile-card">
        <form className="form-stack" onSubmit={submit}>
          <TextField
            label="Current password"
            type="password"
            autoComplete="current-password"
            value={form.old_password}
            onChange={(value) => update("old_password", value)}
            required
          />
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            value={form.password}
            onChange={(value) => update("password", value)}
            required
          />
          <TextField
            label="Confirm new password"
            type="password"
            autoComplete="new-password"
            value={form.password_confirm}
            onChange={(value) => update("password_confirm", value)}
            required
          />
          {message && <p className="form-success" role="status">{message}</p>}
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="button button-primary form-submit" type="submit" disabled={busy}>
            {busy ? "Updating password…" : "Update password"} <span aria-hidden="true">→</span>
          </button>
        </form>
      </section>
    </main>
  );
}

function ShortenPage() {
  const [url, setUrl] = useState("");
  const [result, setResult] = useState(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError("");
    setResult(null);
    setCopied(false);
    setBusy(true);
    try {
      const data = await apiRequest("/api/shorten/", {
        method: "POST",
        body: { url },
      });
      setResult(data);
    } catch (requestError) {
      setError(requestError.message);
    } finally {
      setBusy(false);
    }
  }

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(result.short_url);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      setError("Copy failed. Select the short link and copy it manually.");
    }
  }

  return (
    <main className="content-page">
      <PageHeading eyebrow="MAKE IT SHORT" title="A shorter link starts here." description="Paste the full destination, and we’ll make it easier to share." />
      <section className="content-card shorten-card">
        <form className="form-stack" onSubmit={submit}>
          <TextField
            label="Destination URL"
            type="url"
            placeholder="https://example.com/a/long/path"
            value={url}
            onChange={setUrl}
            required
          />
          {error && <p className="form-error" role="alert">{error}</p>}
          <button className="button button-primary form-submit" type="submit" disabled={busy}>
            {busy ? "Making your link…" : "Shorten URL"} <span aria-hidden="true">→</span>
          </button>
        </form>
        {result && (
          <div className="short-result" aria-live="polite">
            <div className="short-result-copy">
              <span>YOUR SHORT LINK</span>
              <a href={result.short_url} target="_blank" rel="noreferrer">{result.short_url}</a>
              <p title={result.original_url}>{result.original_url}</p>
            </div>
            <button className="button button-secondary" type="button" onClick={copyLink}>
              {copied ? "Copied" : "Copy link"}
            </button>
          </div>
        )}
      </section>
    </main>
  );
}

function AuthPageShell({ label, title, subtitle, alternate, children }) {
  return (
    <main className="auth-page">
      <section className="auth-intro">
        <p className="eyebrow"><span /> {label}</p>
        <h1>{title}</h1>
        <p>{subtitle}</p>
        <div className="auth-decoration" aria-hidden="true">↗</div>
      </section>
      <section className="content-card auth-card">
        {children}
        <div className="auth-alternate">{alternate}</div>
      </section>
    </main>
  );
}

function PageHeading({ eyebrow, title, description }) {
  return (
    <div className="page-heading">
      <p className="eyebrow"><span /> {eyebrow}</p>
      <h1>{title}</h1>
      <p>{description}</p>
    </div>
  );
}

function TextField({
  label,
  type = "text",
  value,
  onChange,
  autoComplete,
  placeholder,
  readOnly = false,
  required = false,
}) {
  return (
    <label className="text-field">
      <span>{label}</span>
      <input
        type={type}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        autoComplete={autoComplete}
        placeholder={placeholder}
        readOnly={readOnly}
        required={required}
      />
    </label>
  );
}

function NotFoundPage() {
  return (
    <main className="content-page not-found">
      <p className="eyebrow"><span /> PAGE NOT FOUND</p>
      <h1>This link went nowhere.</h1>
      <Link className="button button-primary" to="/">Back home <span aria-hidden="true">→</span></Link>
    </main>
  );
}

export default AppLayout;
