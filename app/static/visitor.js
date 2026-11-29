const byId = id => document.getElementById(id);
const message = text => {
  const status = byId('status');
  status.textContent = text;
  status.dataset.tone = /^(PASS|FIXED)/.test(text) ? 'success' :
    /failed|BLOCKED|MISMATCH|INCONCLUSIVE/i.test(text) ? 'failure' : 'neutral';
};
let snapshot;
let picked;
function setInspectBusy(busy) {
  for (const control of byId('inspect').querySelectorAll('button, input')) control.disabled = busy;
}
document.querySelectorAll('[data-example]').forEach(button => button.onclick = () => {
  byId('url').value = button.dataset.example;
  picked = {url: button.dataset.example, digest: button.dataset.snapshot, blocks: button.dataset.blocks.split(',').map(Number)};
  byId('inspect').requestSubmit();
});
async function request(path, body) {
  const response = await fetch('/quickstart/' + path, body === undefined ? {} : {
    method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(body)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Request could not be completed.');
  return data;
}

byId('inspect').onsubmit = async event => {
  event.preventDefault();
  if (byId('url').disabled) return;
  setInspectBusy(true);
  byId('blocks').hidden = true;
  byId('download').hidden = true;
  byId('receipt').replaceChildren();
  byId('timeline').replaceChildren();
  message('Fetching the documentation…');
  try {
    const data = await request('inspect', {url: byId('url').value});
    snapshot = data.snapshot;
    byId('setup').textContent = 'Baseline setup · ' + (data.setup.packages.join(', ') || 'Python standard library') +
      (data.setup.packages.length ? ' · ' + data.setup.source : '');
    const choices = byId('choices');
    choices.replaceChildren();
    const other = byId('other-choices');
    other.replaceChildren();
    for (const block of data.blocks) {
      const details = document.createElement('details');
      const label = document.createElement('label');
      const check = document.createElement('input');
      check.type = 'checkbox';
      check.value = block.id;
      check.checked = (picked?.url === data.source && picked.digest === snapshot ? picked.blocks : data.suggested).includes(block.id);
      check.disabled = Boolean(block.reason);
      label.append(check, ' Block ' + block.id + (block.install ? ' · install' : block.expected ? ' · documented output' : ''));
      const summary = document.createElement('summary');
      summary.textContent = block.text.split('\n')[0].slice(0, 100) || 'View block';
      const pre = document.createElement('pre');
      pre.textContent = block.text;
      details.append(summary, pre);
      if (block.reason) label.append(' · ' + block.reason);
      details.open = check.checked;
      (check.checked ? choices : other).append(label, details);
    }
    byId('alternatives').hidden = !other.children.length;
    byId('alternatives').open = !choices.children.length;
    byId('blocks').hidden = !data.blocks.some(block => !block.reason);
    message(byId('blocks').hidden ? 'BLOCKED · No supported Python blocks on this page.' : 'Snapshot ready to review.');
  } catch (error) { message(error.message); }
  finally { setInspectBusy(false); }
};

async function follow(id) {
  const row = await request('run/' + id);
  message(row.label + (row.position ? ' · position ' + row.position : '') + (row.reason ? ' · ' + row.reason : ''));
  const timeline = byId('timeline');
  timeline.replaceChildren(...(row.events || []).map(event => {
    const li = document.createElement('li');
    li.append(event.seconds.toFixed(1) + ' s · ' + event.stage);
    return li;
  }));
  if (Object.hasOwn(row, 'position')) {
    await new Promise(resolve => setTimeout(resolve, 1300));
    return follow(id);
  }
  for (const attempt of row.attempts || []) {
    const line = document.createElement('p');
    line.textContent = 'Restored ' + attempt.checkpoint + ' in ' + (attempt.restore_ms/1000).toFixed(1) + ' s' + (Number.isInteger(attempt.exit) ? ' · exit ' + attempt.exit : '') + ' · ' + attempt.label +
      (attempt.missing_import ? ' · missing ' + attempt.missing_import : '') + (attempt.repair ? ' → ' + attempt.repair : '');
    byId('receipt').append(line);
  }
  if (row.jev) {
    const judgment = document.createElement('p');
    judgment.textContent = 'Jev assessment · ' + row.jev.category;
    byId('receipt').append(judgment);
  }
  if (row.matched_output) {
    const heading = document.createElement('h3');
    heading.textContent = 'Output matched the documentation';
    const output = document.createElement('pre');
    output.textContent = row.matched_output;
    byId('receipt').append(heading, output);
  }
  if (row.download) {
    byId('download').href = '/quickstart/run/' + id + '/starter.zip';
    byId('download').hidden = false;
  }
}

byId('blocks').onsubmit = async event => {
  event.preventDefault();
  const blocks = [...byId('blocks').querySelectorAll(':checked')].map(el => Number(el.value)).sort((a, b) => a-b);
  if (!blocks.length) return message('Choose at least one Python example.');
  const button = byId('blocks').querySelector('button');
  button.disabled = true;
  setInspectBusy(true);
  try {
    const run = await request('run', {snapshot, blocks});
    sessionStorage.setItem('quickstart-receipt', run.id);
    byId('blocks').hidden = true;
    byId('status').scrollIntoView({block: 'center', behavior: 'smooth'});
    await follow(run.id);
  } catch (error) { message(error.message); }
  finally { button.disabled = false; setInspectBusy(false); }
};
const last = sessionStorage.getItem('quickstart-receipt');
if (last) {
  setInspectBusy(true);
  follow(last).catch(error => message(error.message)).finally(() => setInspectBusy(false));
}
