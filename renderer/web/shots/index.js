// The shot library. Every scene in current_data.json names one of these in
// `visual.shot`; agents/01_content_agent.md documents each one's parameters.
import location from './location.js';
import date from './date.js';
import documentShot from './document.js';
import cipher from './cipher.js';
import photo from './photo.js';
import count from './count.js';
import list from './list.js';
import timeline from './timeline.js';
import question from './question.js';

export const SHOTS = { location, date, document: documentShot, cipher, photo, count, list, timeline, question };
