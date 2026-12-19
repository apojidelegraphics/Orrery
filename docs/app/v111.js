/* Orrery 1.1.1: on a phone the Ask Orrery pill sits above the orbit (not on top of the ring names) with a shorter hint. */
(function () {
  const mq = window.matchMedia('(max-width: 760px)');
  function place() {
    const pill = document.getElementById('askpill'), stage = document.getElementById('stage'), input = document.getElementById('askpill-in');
    if (!pill || !stage) return;
    if (mq.matches && pill.parentElement === stage) stage.parentElement.insertBefore(pill, stage);
    else if (!mq.matches && pill.parentElement !== stage) stage.appendChild(pill);
    if (input) input.placeholder = mq.matches ? 'Ask Orrery about your agents…' : 'Ask Orrery about your agents, routines or costs…';
  }
  (mq.addEventListener ? mq.addEventListener('change', place) : mq.addListener(place));
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', place); else place();
})();
