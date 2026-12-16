'use strict';

// Voice input and playback belong to this browser tab; the API still receives text.
window.createVoiceControls = function ({ send, isBusy, hasSession }) {
  const mic = document.querySelector('#microphone');
  const micLabel = document.querySelector('#microphone-label');
  const readButton = document.querySelector('#read-replies');
  const readState = document.querySelector('#read-state');
  const status = document.querySelector('#voice-status');
  const input = document.querySelector('#message');
  const counter = document.querySelector('#counter');
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  const synth = window.speechSynthesis;
  const canRead = Boolean(synth && window.SpeechSynthesisUtterance);
  const canListen = Boolean(Recognition && window.isSecureContext);
  const hint = 'Kliknij Mikrofon. Gdy zobaczysz „Słucham”, powiedz wiadomość po polsku.';
  const fallback = 'Otwórz aplikację w Chrome lub kliknij pole wiadomości i naciśnij Win+H.';
  const denied = 'Brak dostępu do mikrofonu. Zezwól tej stronie na użycie mikrofonu i sprawdź dostęp w ustawieniach prywatności Windows.';
  const noDevice = 'Brak dostępnego mikrofonu. Sprawdź podłączenie i urządzenie wejściowe w ustawieniach dźwięku.';
  const readyHint = canListen ? hint : (Recognition
    ? 'Mikrofon wymaga adresu localhost lub bezpiecznego połączenia HTTPS.'
    : 'Ta przeglądarka nie udostępnia rozpoznawania mowy. ' + fallback);
  let active = null, reading = false, utterance = null, lastReply = '';

  function setStatus(text) { status.textContent = text; }
  function setInput(text) {
    input.value = text;
    counter.textContent = `${input.value.length} / ${input.maxLength}`;
  }
  function update() {
    const listening = active?.phase === 'listening';
    const stopping = active?.phase === 'stopping';
    mic.disabled = !canListen || (!active && (isBusy() || !hasSession())) || stopping;
    mic.setAttribute('aria-pressed', String(listening));
    mic.classList.toggle('is-listening', listening);
    micLabel.textContent = listening ? 'Zatrzymaj mikrofon' : stopping ? 'Kończę…' : active ? 'Anuluj' : 'Mikrofon';
    readButton.disabled = !canRead;
    readButton.setAttribute('aria-pressed', String(reading));
    readState.textContent = reading ? 'ON' : 'OFF';
  }
  function stopReading() {
    utterance = null;
    if (canRead) synth.cancel();
  }
  function armTimer(request, delay, action) {
    clearTimeout(request.timer);
    request.timer = setTimeout(() => {
      if (active === request) action();
    }, delay);
  }
  function release(request) {
    if (active !== request) return false;
    clearTimeout(request.timer);
    active = null;
    request.stream?.getTracks().forEach(track => track.stop());
    if (request.draft !== undefined) {
      input.readOnly = request.wasReadOnly;
      setInput(request.draft);
    }
    update();
    return true;
  }
  function cancelListening(message = 'Anulowano wypowiedź. Nic nie wysłano.') {
    if (!active) return;
    const request = active;
    release(request); // Ignore late results/end events from an aborted recording.
    try { request.recognition?.abort(); } catch (_) { /* Already stopped. */ }
    setStatus(message);
  }
  function cancel() {
    cancelListening();
    stopReading();
    setStatus(readyHint);
  }

  function normalizeSpeech(text) {
    let result = text.trim()
      .replace(/\b(?:a)\s*(?:1\s*0\s*1|sto\s+jeden)\b/giu, 'A101')
      .replace(/\b(?:b|be)\s*(?:2\s*0\s*2|dwieście\s+dwa)\b/giu, 'B202')
      .replace(/\b(?:c|ce)\s*(?:3\s*0\s*3|trzysta\s+trzy)\b/giu, 'C303');
    const hours = ['ósmej', 'dziewiątej', 'dziesiątej', 'jedenastej', 'dwunastej', 'trzynastej',
      'czternastej', 'piętnastej', 'szesnastej', 'siedemnastej', 'osiemnastej', 'dziewiętnastej', 'dwudziestej'];
    hours.forEach((word, i) => {
      // Only a whole hour: do not discard unrecognised spoken minutes.
      const pattern = new RegExp(`\\b(o|od)\\s+${word}(?=\\s*(?:na\\b|przez\\b|[,.!?]|$))`, 'giu');
      result = result.replace(pattern, (_, prefix) => `${prefix} ${String(i + 8).padStart(2, '0')}:00`);
    });
    const durations = [['pół godziny', 30], ['półtorej godziny', 90], ['jedną godzinę', 60],
      ['godzinę', 60], ['dwie godziny', 120], ['trzy godziny', 180], ['cztery godziny', 240]];
    durations.forEach(([words, minutes]) => {
      result = result.replace(new RegExp(`\\b(na|przez)\\s+${words.replaceAll(' ', '\\s+')}(?!\\p{L})`, 'giu'), `$1 ${minutes} minut`);
    });
    return result;
  }

  function stopListening() {
    const request = active;
    if (!request || request.phase === 'stopping') return;
    if (request.phase !== 'listening') {
      cancelListening();
      return;
    }
    request.phase = 'stopping';
    update();
    setStatus('Kończę rozpoznawanie wypowiedzi…');
    armTimer(request, 5000, () => cancelListening('Brak odpowiedzi z usługi rozpoznawania mowy. ' + fallback));
    try { request.recognition.stop(); }
    catch (_) { cancelListening('Nie udało się zakończyć rozpoznawania. Spróbuj ponownie.'); }
  }

  function beginRecognition(request, track) {
    request.phase = 'starting';
    setStatus(track ? 'Mikrofon dostępny. Czekam na rozpoznawanie mowy…'
      : 'Czekam na dostęp do mikrofonu. Jeśli pojawi się pytanie, wybierz „Zezwól”.');
    armTimer(request, track ? 6000 : 15000, () => cancelListening(
      (track ? 'Mikrofon jest dostępny, ale rozpoznawanie mowy nie ruszyło. '
        : 'Przeglądarka nie rozpoczęła nasłuchiwania. Sprawdź dostęp do mikrofonu. ') + fallback));

    const recognition = request.recognition = new Recognition();
    recognition.lang = 'pl-PL';
    recognition.continuous = false;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;

    function listening() {
      if (active !== request || request.phase !== 'starting') return;
      request.phase = 'listening';
      request.draft = input.value;
      request.wasReadOnly = input.readOnly;
      input.readOnly = true;
      update();
      setStatus('Słucham… Mów teraz. Po zakończeniu wyślę wiadomość. Esc anuluje.');
      armTimer(request, 30000, stopListening);
    }
    recognition.onstart = listening;
    recognition.onaudiostart = listening;
    recognition.onspeechstart = listening;
    recognition.onresult = event => {
      if (active !== request) return;
      listening();
      const finals = [], preview = [];
      for (const result of Array.from(event.results)) {
        const text = result[0]?.transcript || '';
        preview.push(text);
        if (result.isFinal) finals.push(text);
      }
      request.finalText = normalizeSpeech(finals.join(' '));
      setInput([request.draft.trim(), normalizeSpeech(preview.join(' '))].filter(Boolean).join(' '));
    };
    recognition.onerror = event => {
      if (active !== request) return;
      const errors = {
        'not-allowed': denied,
        'service-not-allowed': 'Przeglądarka zablokowała rozpoznawanie mowy. ' + fallback,
        'audio-capture': noDevice,
        'no-speech': 'Nie usłyszałem wypowiedzi. Kliknij mikrofon i spróbuj ponownie.',
        'network': 'Nie można połączyć się z usługą rozpoznawania mowy. Sprawdź internet. ' + fallback,
        'language-not-supported': 'Ta przeglądarka nie rozpoznaje mowy po polsku. ' + fallback,
        'aborted': 'Nasłuchiwanie przerwane. Możesz ponownie włączyć mikrofon.'
      };
      cancelListening(errors[event.error] || 'Nie udało się rozpoznać wypowiedzi. Spróbuj ponownie.');
    };
    recognition.onnomatch = () => {
      if (active === request) cancelListening('Nie udało się rozpoznać wypowiedzi. Kliknij mikrofon i spróbuj ponownie.');
    };
    recognition.onend = () => {
      if (!release(request)) return;
      if (request.phase === 'starting') {
        setStatus('Przeglądarka zakończyła rozpoznawanie przed rozpoczęciem nasłuchiwania. ' + fallback);
        return;
      }
      if (!request.finalText) {
        setStatus('Brak rozpoznanej wypowiedzi. Kliknij mikrofon i spróbuj ponownie.');
        return;
      }
      const text = [request.draft.trim(), request.finalText].filter(Boolean).join(' ');
      setInput(text);
      if (text.length > input.maxLength) {
        setStatus(`Wypowiedź przekracza ${input.maxLength} znaków. Skróć tekst i wyślij go ręcznie.`);
        return;
      }
      if (isBusy() || !hasSession()) {
        setStatus('Wypowiedź została wpisana. Rozpocznij sesję lub poczekaj na odpowiedź, a potem kliknij Wyślij.');
        return;
      }
      setStatus('Wysyłam rozpoznaną wiadomość…');
      send(text);
    };
    if (track) recognition.start(track);
    else recognition.start();
  }

  async function startListening() {
    if (!canListen || isBusy() || !hasSession() || active) return;
    stopReading();
    const request = { phase: 'permission', finalText: '' };
    active = request;
    update();
    try {
      const media = window.navigator?.mediaDevices;
      if (!media?.getUserMedia) {
        beginRecognition(request);
        return;
      }
      setStatus('Czekam na dostęp do mikrofonu. Jeśli pojawi się pytanie, wybierz „Zezwól”.');
      armTimer(request, 15000, () => cancelListening('Brak odpowiedzi na prośbę o dostęp. Sprawdź uprawnienia mikrofonu obok adresu strony i kliknij Mikrofon ponownie.'));
      const stream = await media.getUserMedia({ audio: true });
      // The permission dialog can outlive a cancellation, timeout or session change.
      if (active !== request) {
        stream.getTracks().forEach(track => track.stop());
        return;
      }
      request.stream = stream;
      const [track] = stream.getAudioTracks();
      if (!track || track.readyState !== 'live') {
        cancelListening(noDevice);
        return;
      }
      track.onended = () => {
        if (active === request && request.phase !== 'stopping') cancelListening(noDevice);
      };
      beginRecognition(request, track);
    } catch (error) {
      if (active !== request) return;
      const errors = {
        NotAllowedError: denied,
        SecurityError: denied,
        NotFoundError: noDevice,
        NotReadableError: 'Nie udało się otworzyć mikrofonu. Sprawdź, czy inna aplikacja nie używa go na wyłączność.',
        AbortError: 'Uruchamianie mikrofonu zostało przerwane. Spróbuj ponownie.'
      };
      cancelListening(errors[error.name] || 'Nie można uruchomić rozpoznawania mowy. ' + fallback);
    }
  }

  function speak(text) {
    lastReply = text;
    if (!reading || !canRead || active || document.querySelector('#page-chat').hidden || document.hidden) return;
    stopReading();
    const next = new window.SpeechSynthesisUtterance(text);
    next.lang = 'pl-PL';
    next.rate = 1;
    const voices = synth.getVoices();
    const polish = voices.filter(voice => /^pl(?:[-_]|$)/i.test(voice.lang));
    const voice = polish.find(v => v.localService) || polish[0];
    if (voice) next.voice = voice;
    utterance = next;
    next.onstart = () => { if (utterance === next) setStatus('Asystent czyta odpowiedź. Przełącz na OFF, aby przerwać.'); };
    next.onend = () => { if (utterance === next) { utterance = null; setStatus(readyHint); } };
    next.onerror = event => {
      if (utterance !== next) return;
      utterance = null;
      if (!['canceled', 'interrupted'].includes(event.error)) setStatus('Nie udało się odczytać odpowiedzi. Sprawdź głosy języka polskiego w przeglądarce lub systemie.');
    };
    try { synth.speak(next); }
    catch (_) { utterance = null; setStatus('Czytanie odpowiedzi jest niedostępne. Odpowiedź pozostaje w rozmowie.'); }
  }

  mic.addEventListener('click', () => active ? stopListening() : startListening());
  input.addEventListener('input', () => {
    if (active && active.draft === undefined) cancelListening();
  });
  readButton.addEventListener('click', () => {
    if (!canRead) return;
    reading = !reading;
    update();
    if (reading) {
      if (lastReply) speak(lastReply);
      else if (!active) setStatus('Czytanie odpowiedzi włączone.');
    } else {
      stopReading();
      if (!active) setStatus('Czytanie odpowiedzi wyłączone.');
    }
  });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && active) cancelListening();
  });
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancel(); });
  window.addEventListener('pagehide', cancel);
  if (canRead) {
    synth.getVoices();
    synth.addEventListener('voiceschanged', () => synth.getVoices());
  }
  setStatus(readyHint);
  if (!canRead) readButton.title = 'Ta przeglądarka nie udostępnia czytania tekstu na głos.';
  update();
  return { speak, cancel, update, reset() { cancel(); lastReply = ''; } };
};
