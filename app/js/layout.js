// Page layout. On a wide screen the replay fills the window and everything
// else sits on panels around it: the practice on the left, this shot on the
// right, the player along the bottom and the findings on a sheet over the top.
// Narrower screens get one column, in reading order.

const $ = (id) => document.getElementById(id);

export const theatre = window.matchMedia('(min-width: 1181px) and (min-height: 640px)');

function sections() {
  return [...$('findings-body').querySelectorAll('.model')].filter((s) => !s.hidden);
}

function buildTabs() {
  const tabs = $('findings-tabs');
  tabs.replaceChildren();
  for (const s of sections()) {
    const b = document.createElement('button');
    b.type = 'button';
    b.dataset.for = s.id;
    b.textContent = s.dataset.tab ?? s.querySelector('h2').textContent;
    b.addEventListener('click', () => {
      $('findings-body').scrollTo({ top: s.offsetTop - $('findings-body').offsetTop, behavior: 'smooth' });
    });
    tabs.appendChild(b);
  }
  markTab();
}

function markTab() {
  const body = $('findings-body');
  const top = body.scrollTop + 40;
  let on = null;
  for (const s of sections()) if (s.offsetTop - body.offsetTop <= top) on = s.id;
  if (!on) on = sections()[0]?.id;
  // scrolled to the end: the last section can't reach the top, so mark it once it's in view
  if (body.scrollTop > 0 && body.scrollTop + body.clientHeight >= body.scrollHeight - 2) on = sections().at(-1)?.id ?? on;
  $('findings-tabs').querySelectorAll('button').forEach((b) => b.setAttribute('aria-current', String(b.dataset.for === on)));
}

export function openFindings(open = true) {
  if (!theatre.matches) {
    if (open) sections()[0]?.scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  document.body.classList.toggle('findings-open', open);
  $('findings').inert = !open;
  $('scrim').hidden = !open;
  $('open-findings').setAttribute('aria-expanded', String(open));
  if (open) {
    closeTiles();
    buildTabs();
    $('close-findings').focus({ preventScroll: true });
  }
}

function setPanels(hidden) {
  document.body.classList.toggle('panels-hidden', hidden);
  $('toggle-panels').setAttribute('aria-pressed', String(hidden));
  $('toggle-panels').textContent = hidden ? 'Show panels' : 'Hide panels';
  $('rail-left').inert = hidden && theatre.matches;
  $('rail-right').inert = hidden && theatre.matches;
  if (hidden) closeTiles();
  relayout();
}

function closeTiles(except = null) {
  document.querySelectorAll('.takeaway.is-open').forEach((t) => {
    if (t === except) return;
    t.classList.remove('is-open');
    t.querySelector('.tile')?.setAttribute('aria-expanded', 'false');
  });
}

// The part of the replay not covered by panels, as insets from the stage's
// edges, so the 3D view can centre the play in it.
export function safeArea() {
  if (!theatre.matches) return null;
  const stage = $('stage').getBoundingClientRect();
  const open = !document.body.classList.contains('panels-hidden');
  return {
    left: open ? $('rail-left').getBoundingClientRect().right - stage.left : 0,
    right: open ? stage.right - $('rail-right').getBoundingClientRect().left : 0,
    top: $('stage').querySelector('.views').getBoundingClientRect().bottom - stage.top,
    bottom: stage.bottom - $('replay').getBoundingClientRect().top,
  };
}

const relayout = () => document.dispatchEvent(new Event('layoutchange'));

// After a shot is picked somewhere else on the page, bring the replay into view.
export function showShot() {
  if (theatre.matches) {
    openFindings(false);
    closeTiles();
    return;
  }
  $('shot-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export function showMap() {
  if (theatre.matches) {
    openFindings(false);
    closeTiles();
    setPanels(false);
    $('map-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
    return;
  }
  $('map-title').scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export function wireLayout() {
  const findings = $('findings');
  findings.inert = theatre.matches;
  $('open-findings').addEventListener('click', () => openFindings(!document.body.classList.contains('findings-open')));
  $('close-findings').addEventListener('click', () => openFindings(false));
  $('scrim').addEventListener('click', () => openFindings(false));
  $('findings-body').addEventListener('scroll', markTab, { passive: true });
  $('toggle-panels').addEventListener('click', () => setPanels(!document.body.classList.contains('panels-hidden')));

  // the practice tiles open into the full card beside the panel
  $('takeaways').addEventListener('click', (e) => {
    const tile = e.target.closest('.tile');
    if (!tile) return;
    const card = tile.closest('.takeaway');
    const open = !card.classList.contains('is-open');
    closeTiles(card);
    card.classList.toggle('is-open', open);
    tile.setAttribute('aria-expanded', String(open));
  });
  document.addEventListener('pointerdown', (e) => {
    if (!e.target.closest('.takeaway')) closeTiles();
    const primer = $('primer');
    if (primer.open && !e.target.closest('#primer')) primer.open = false;
  });

  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') {
      if (document.body.classList.contains('findings-open')) openFindings(false);
      closeTiles();
      $('primer').open = false;
      return;
    }
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.target.closest?.('input, select, textarea')) return;
    if (e.key === 'h' && theatre.matches) setPanels(!document.body.classList.contains('panels-hidden'));
  });

  const sync = () => {
    if (!theatre.matches) {
      openFindings(false);
      document.body.classList.remove('findings-open');
      findings.inert = false;
      $('scrim').hidden = true;
    } else if (!document.body.classList.contains('findings-open')) {
      findings.inert = true;
    }
    setPanels(document.body.classList.contains('panels-hidden') && theatre.matches);
  };
  theatre.addEventListener('change', sync);
  // the dock grows when its key opens
  new ResizeObserver(relayout).observe($('replay'));
  sync();
}
