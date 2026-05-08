const pet = document.querySelector('#pet');
const bubble = document.querySelector('#bubble');

const clickLines = [
  '我在，刚刚是你叫我吗？',
  '今天我会乖乖在桌面上散步。',
  '右键菜单里可以立刻触发特殊事件。',
  '长按我一下，就可以把我拖到想放的位置。',
  '现在我会尽量不挡住你的浏览器。'
];

const eventLines = {
  border: '我去浏览器边框上走一圈。',
  push: '嘿咻，我要推着浏览器走了。',
  peek: '我从窗口旁边探头看看。',
  patrol: '边框巡逻开始。',
  fallback: '没找到浏览器，我先在桌面上走走。'
};

let settings = {
  walking: true,
  specialEvents: true,
  bubbles: true,
  alwaysOnTop: true
};

let bubbleTimer;
let isBusy = false;
let direction = 1;
let dragTimer = null;
let dragLoop = null;
let dragOffset = { x: 0, y: 0 };
let didDrag = false;
let pointerIsDown = false;

function randomItem(items) {
  return items[Math.floor(Math.random() * items.length)];
}

function say(text, duration = 2600) {
  if (!settings.bubbles) return;
  clearTimeout(bubbleTimer);
  bubble.textContent = text;
  bubble.classList.remove('hidden');
  bubbleTimer = setTimeout(() => {
    bubble.classList.add('hidden');
  }, duration);
}

function hideBubble() {
  clearTimeout(bubbleTimer);
  bubble.classList.add('hidden');
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

function setFacing(dx) {
  if (dx > 0) {
    pet.classList.remove('face-left');
    pet.classList.add('face-right');
  } else if (dx < 0) {
    pet.classList.remove('face-right');
    pet.classList.add('face-left');
  }
}

async function moveInSteps(targetX, targetY, steps = 36, delay = 22) {
  const current = await window.petApi.getBounds();
  if (!current) return;

  const startX = current.x;
  const startY = current.y;
  setFacing(targetX - startX);

  pet.classList.add('walking');
  for (let i = 1; i <= steps; i += 1) {
    const t = i / steps;
    const eased = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
    const x = startX + (targetX - startX) * eased;
    const y = startY + (targetY - startY) * eased;
    await window.petApi.moveTo(x, y);
    await sleep(delay);
  }
  pet.classList.remove('walking');
}

async function driftStep() {
  if (isBusy || !settings.walking) return;
  isBusy = true;
  const current = await window.petApi.getBounds();
  if (!current) {
    isBusy = false;
    return;
  }

  const dx = (Math.random() * 120 + 60) * direction;
  const dy = Math.random() * 38 - 19;
  direction *= Math.random() > 0.68 ? -1 : 1;

  await moveInSteps(current.x + dx, current.y + dy, 38, 28);
  isBusy = false;
}

function scheduleWalk() {
  const nextDelay = 1700 + Math.random() * 2600;
  setTimeout(async () => {
    if (settings.walking) {
      await driftStep();
    }
    scheduleWalk();
  }, nextDelay);
}

async function withBrowserWindow(callback) {
  const result = await window.petApi.getBrowserWindow();
  if (!result || !result.ok) {
    say(eventLines.fallback);
    await driftStep();
    return;
  }
  await callback(result.window);
}

async function jumpToBrowserBorder() {
  say(eventLines.border);
  await withBrowserWindow(async (browser) => {
    isBusy = true;
    pet.classList.add('jumping');
    await moveInSteps(browser.left + browser.width * 0.55 - 130, browser.top - 34, 28, 18);
    await sleep(500);
    pet.classList.remove('jumping');
    isBusy = false;
  });
}

async function patrolBrowserBorder() {
  say(eventLines.patrol);
  await withBrowserWindow(async (browser) => {
    isBusy = true;
    const y = browser.top - 34;
    await moveInSteps(browser.left + 28, y, 28, 20);
    await moveInSteps(browser.left + browser.width - 260, y, 56, 22);
    await moveInSteps(browser.left + browser.width * 0.48 - 130, y, 32, 22);
    isBusy = false;
  });
}

async function pushBrowserWindow() {
  say(eventLines.push, 3200);
  await withBrowserWindow(async (browser) => {
    isBusy = true;
    const distance = 210;
    const steps = 34;
    const startX = browser.left - 205;
    const startY = browser.top + Math.min(230, Math.max(80, browser.height * 0.45));
    await moveInSteps(startX, startY, 30, 18);

    pet.classList.add('pushing');
    setFacing(1);
    const petMotion = moveInSteps(startX + distance, startY, steps, 42);
    const browserMotion = window.petApi.pushBrowser(browser.handle, distance, steps);
    await Promise.all([petMotion, browserMotion]);
    pet.classList.remove('pushing');
    isBusy = false;
  });
}

async function peekAtWindow() {
  say(eventLines.peek);
  await withBrowserWindow(async (browser) => {
    isBusy = true;
    await moveInSteps(browser.left + browser.width - 190, browser.top + 70, 26, 20);
    await sleep(800);
    await window.petApi.nudgeBrowser(browser.handle, 0, 10);
    await window.petApi.nudgeBrowser(browser.handle, 0, -10);
    isBusy = false;
  });
}

async function runSpecialEvent(force = false) {
  if (isBusy || (!force && !settings.specialEvents)) return;
  const events = [jumpToBrowserBorder, patrolBrowserBorder, pushBrowserWindow, peekAtWindow];
  await randomItem(events)();
}

function scheduleSpecialEvents(firstRun = false) {
  const nextDelay = firstRun ? 6000 : 9000 + Math.random() * 9000;
  setTimeout(async () => {
    if (settings.specialEvents) {
      await runSpecialEvent();
    }
    scheduleSpecialEvents();
  }, nextDelay);
}

function clearDragTimer() {
  clearTimeout(dragTimer);
  dragTimer = null;
}

async function stopDrag() {
  pointerIsDown = false;
  clearDragTimer();
  if (dragLoop) {
    clearInterval(dragLoop);
    dragLoop = null;
  }
  pet.classList.remove('dragging');
  await window.petApi.setInputLock(false);
  setTimeout(() => {
    didDrag = false;
  }, 80);
}

pet.addEventListener('contextmenu', async (event) => {
  event.preventDefault();
  pet.classList.add('menu-open');
  await window.petApi.showMenu();
  setTimeout(() => pet.classList.remove('menu-open'), 240);
});

pet.addEventListener('pointerdown', async (event) => {
  if (event.button !== 0 || isBusy) return;
  pointerIsDown = true;
  await window.petApi.setInputLock(true);
  pet.setPointerCapture(event.pointerId);
  const bounds = await window.petApi.getBounds();
  if (!bounds) return;

  dragOffset = {
    x: event.screenX - bounds.x,
    y: event.screenY - bounds.y
  };

  dragTimer = setTimeout(() => {
    if (!pointerIsDown) return;
    didDrag = true;
    isBusy = true;
    pet.classList.add('dragging');
    dragLoop = setInterval(() => {
      window.petApi.dragToCursor(dragOffset.x, dragOffset.y);
    }, 16);
  }, 300);
});

pet.addEventListener('pointerup', async (event) => {
  if (pet.hasPointerCapture(event.pointerId)) {
    pet.releasePointerCapture(event.pointerId);
  }
  const wasDragging = didDrag;
  await stopDrag();
  if (wasDragging) {
    isBusy = false;
  }
});

pet.addEventListener('pointercancel', stopDrag);
pet.addEventListener('lostpointercapture', () => {
  if (!pointerIsDown) stopDrag();
});

pet.addEventListener('click', () => {
  if (didDrag || isBusy) return;
  clearDragTimer();
  window.petApi.setInputLock(false);
  say(randomItem(clickLines));
});

window.petApi.onSettings((nextSettings) => {
  settings = { ...settings, ...nextSettings };
  if (!settings.bubbles) {
    hideBubble();
  }
});

window.petApi.onRunSpecialNow(() => {
  runSpecialEvent(true);
});

say('我是艾玛，现在不会挡住你的浏览器啦。', 3200);
scheduleWalk();
scheduleSpecialEvents(true);
