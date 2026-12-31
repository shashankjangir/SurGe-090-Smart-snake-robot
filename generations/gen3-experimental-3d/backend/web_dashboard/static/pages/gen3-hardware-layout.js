'use strict';

// Hardware tab layout: the single preset picker, the Joints views and the folded sections.
{
  const picker = $('hardware-preset');
  const search = $('hardware-preset-search');
  const lists = [['operate-preset', 'Saved and trained'], ['operate-spatial-preset', '3D gaits']];

  const refill = () => {
    const previous = picker.value;
    picker.replaceChildren(new Option('Choose a gait', ''));
    for (const [id, label] of lists) {
      const group = document.createElement('optgroup');
      group.label = label;
      // gen3-gait-presets.js already filters the saved list, including descriptions.
      group.append(...Array.from($(id).options)
        .filter(option => option.value && (id === 'operate-preset' || matchesPresetSearch({name: option.text}, search.value)))
        .map(option => new Option(option.text, `${id}|${option.value}`)));
      if (group.children.length) picker.append(group);
    }
    if (picker.options.length === 1) picker.options[0].text = 'No matching presets';
    picker.value = previous;
    if (picker.selectedIndex < 0) picker.value = '';
  };
  picker.onchange = () => {
    const chosen = picker.value;
    const split = chosen.indexOf('|');
    if (split < 0) return;
    const list = $(chosen.slice(0, split));
    list.value = chosen.slice(split + 1);
    list.dispatchEvent(new Event('change', {bubbles: true}));
    picker.value = chosen; // Loading a draft clears the picker; this one was chosen here.
  };
  search.addEventListener('input', refill);
  for (const [id] of lists) new MutationObserver(refill).observe($(id), {childList: true});
  refill();
}

const jointViewsAnimated = initAnimatedBackground($('joint-views'), {trackActive: true});

function showJointView(view) {
  const card = $('joint-views').closest('.card');
  card.dataset.view = view;
  for (const button of $('joint-views').querySelectorAll('[data-show]')) {
    button.classList.toggle('active', button.dataset.show === view);
    button.setAttribute('aria-pressed', String(button.dataset.show === view));
  }
  for (const part of card.querySelectorAll('[data-joint-view]')) {
    part.hidden = !part.dataset.jointView.split(' ').includes(view);
  }
  jointViewsAnimated?.sync();
}
$('joint-views').addEventListener('click', event => {
  const view = event.target.closest('[data-show]')?.dataset.show;
  if (view) showJointView(view);
});

// A browser cannot point at an invalid field inside a closed section, so Start would silently do nothing.
$('gait-form').addEventListener('invalid', event => {
  const fold = event.target.closest('details');
  if (fold) fold.open = true;
}, true);
