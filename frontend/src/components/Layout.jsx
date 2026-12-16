import React from "react";

export default function Layout({
  title = "General Assessment Exam",
  navLinks = null,
  narrow = false,
  beforeMain = null,
  hideTopbar = false,
  children,
}) {
  return (
    <>
      {!hideTopbar && (
        <header className="topbar">
          <div className="topbar-inner">
            <div className="brand">
              <img src="/accutai-logo.png" alt="Accutai" className="brand-logo" />
              <span className="brand-divider" aria-hidden="true" />
              <span>{title}</span>
            </div>
            <nav className="topbar-nav">{navLinks}</nav>
          </div>
        </header>
      )}
      {beforeMain}
      <main className={narrow ? "container container-narrow" : "container"}>{children}</main>
    </>
  );
}
