// A scream made of nothing but arithmetic. It only plays after somebody asks for it.

let audio;

export function scream() {
  audio ||= new AudioContext();
  audio.resume();
  const now = audio.currentTime;
  const long = 1.1;
  const out = audio.createGain();
  out.gain.setValueAtTime(0.0001, now);
  out.gain.exponentialRampToValueAtTime(0.22, now + 0.05);
  out.gain.setValueAtTime(0.22, now + long * 0.6);
  out.gain.exponentialRampToValueAtTime(0.0001, now + long);
  out.connect(audio.destination);
  // Two throat shapes turn a buzz into something like “AAAH”.
  const shapes = [[900, 6, 1], [1500, 8, 0.6], [2900, 9, 0.25]].map(([pitch, q, level]) => {
    const shape = audio.createBiquadFilter();
    shape.type = "bandpass";
    shape.frequency.value = pitch;
    shape.Q.value = q;
    const gain = audio.createGain();
    gain.gain.value = level * 3;
    shape.connect(gain).connect(out);
    return shape;
  });
  const wobble = audio.createOscillator();
  const depth = audio.createGain();
  wobble.frequency.value = 11;
  depth.gain.value = 28;
  wobble.connect(depth);
  const start = 380 + Math.random() * 120;
  for (const off of [1, 1.013]) {
    const voice = audio.createOscillator();
    voice.type = "sawtooth";
    voice.frequency.setValueAtTime(start * off, now);
    voice.frequency.exponentialRampToValueAtTime(start * 1.9 * off, now + 0.18);
    voice.frequency.exponentialRampToValueAtTime(start * 0.7 * off, now + long);
    depth.connect(voice.frequency);
    for (const shape of shapes) voice.connect(shape);
    voice.start(now);
    voice.stop(now + long);
  }
  wobble.start(now);
  wobble.stop(now + long);
}
