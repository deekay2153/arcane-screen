(function () {
  'use strict';
  var query = new URLSearchParams(location.search);
  var callId = query.get('call'), token = query.get('token'), role = query.get('role');
  var api = '/api/arcane_screen/call-session/' + encodeURIComponent(callId || '') + '/' + encodeURIComponent(token || '');
  var caller = document.getElementById('caller'), status = document.getElementById('status');
  var answerButton = document.getElementById('answer'), declineButton = document.getElementById('decline');
  var hangupButton = document.getElementById('hangup'), remote = document.getElementById('remote');
  var pc = null, stream = null, sequence = 0, polling = false, stopping = false, returnUrl = '', pendingOffer = null, callConnected = false;

  function signal(type, data) {
    return fetch(api, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ role: role, type: type, data: data }) });
  }
  function waitIce() {
    if (pc.iceGatheringState === 'complete') return Promise.resolve();
    return new Promise(function (resolve) {
      var timeout = setTimeout(done, 7000);
      function done() { clearTimeout(timeout); pc.removeEventListener('icegatheringstatechange', changed); resolve(); }
      function changed() { if (pc.iceGatheringState === 'complete') done(); }
      pc.addEventListener('icegatheringstatechange', changed);
    });
  }
  function closeMedia() {
    stopping = true;
    if (stream) stream.getTracks().forEach(function (track) { track.stop(); });
    if (pc) pc.close();
    remote.srcObject = null;
  }
  function returnToDashboard(delay) {
    closeMedia();
    setTimeout(function () { if (returnUrl) location.replace(returnUrl); }, delay || 1200);
  }
  function ensurePeer() {
    if (pc) return;
    pc = new RTCPeerConnection({ iceServers: [] });
    pc.ontrack = function (event) {
      remote.srcObject = event.streams[0]; remote.play().catch(function () {});
      callConnected = true; status.textContent = 'Call in progress';
    };
    pc.onconnectionstatechange = function () {
      if (pc && pc.connectionState === 'connected') { callConnected = true; status.textContent = 'Call in progress'; }
    };
    stream.getTracks().forEach(function (track) { pc.addTrack(track, stream); });
  }
  function answerOffer() {
    if (!pc || !pendingOffer || pc.remoteDescription) return;
    var offer = pendingOffer; pendingOffer = null;
    pc.setRemoteDescription(offer).then(function () { return pc.createAnswer(); })
      .then(function (answer) { return pc.setLocalDescription(answer); }).then(waitIce)
      .then(function () { return signal('answer', pc.localDescription.toJSON()); })
      .catch(function () { status.textContent = 'Could not connect the call.'; });
  }
  function poll() {
    if (stopping || polling) return;
    polling = true;
    fetch(api + '?role=' + role + '&after=' + sequence, { cache: 'no-store' }).then(function (response) {
      if (!response.ok) throw new Error('call expired');
      return response.json();
    }).then(function (data) {
      polling = false;
      returnUrl = data.return_url || returnUrl;
      sequence = data.sequence || sequence;
      if (data.state === 'declined' || data.state === 'missed' || data.state === 'ended') {
        status.textContent = data.state === 'declined' ? 'Call declined.' : (data.state === 'missed' ? 'Call missed.' : 'Call ended.');
        returnToDashboard(1300); return;
      }
      if (data.state === 'accepted') {
        status.textContent = callConnected ? 'Call in progress' : 'Connecting…';
        answerButton.classList.add('hidden'); declineButton.classList.add('hidden'); hangupButton.classList.remove('hidden');
      }
      (data.messages || []).forEach(function (message) {
        if (role === 'callee' && message.type === 'offer') pendingOffer = message.data;
      });
      answerOffer();
      setTimeout(poll, 450);
    }).catch(function () { polling = false; status.textContent = 'Call connection lost.'; returnToDashboard(1800); });
  }
  function accept() {
    if (!window.RTCPeerConnection || !navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      status.textContent = 'Live calls are unavailable in this Android WebView.';
      return;
    }
    answerButton.disabled = true; declineButton.disabled = true;
    status.textContent = 'Opening microphone…';
    navigator.mediaDevices.getUserMedia({ audio: true }).then(function (audioStream) {
      stream = audioStream; ensurePeer();
      return signal('accept');
    }).then(function (response) {
      if (!response.ok) throw new Error('call no longer active');
      status.textContent = 'Connecting…';
      answerButton.classList.add('hidden'); declineButton.classList.add('hidden'); hangupButton.classList.remove('hidden');
      answerOffer();
      poll();
    }).catch(function (error) {
      status.textContent = error && error.name === 'NotAllowedError' ? 'Microphone access was denied.' : 'Could not answer the call.';
      if (stream) { closeMedia(); stream = null; }
      answerButton.disabled = false; declineButton.disabled = false;
    });
  }
  function decline() {
    answerButton.disabled = true; declineButton.disabled = true;
    signal('decline').catch(function () {}).finally(function () {
      status.textContent = 'Call declined.';
      setTimeout(function () { if (returnUrl) location.replace(returnUrl); }, 1400);
    });
  }
  function hangup() {
    signal('hangup').catch(function () {}).finally(function () {
      status.textContent = 'Call ended.'; returnToDashboard(1000);
    });
  }

  if (!callId || !token || role !== 'callee') {
    status.textContent = 'This call link is invalid.';
    answerButton.disabled = declineButton.disabled = true;
    return;
  }
  fetch(api + '?role=callee&after=0', { cache: 'no-store' }).then(function (response) {
    if (!response.ok) throw new Error('expired'); return response.json();
  }).then(function (data) {
    returnUrl = data.return_url || '';
    caller.textContent = data.caller ? 'Call from ' + data.caller : 'Incoming call';
    answerButton.addEventListener('click', accept);
    declineButton.addEventListener('click', decline);
    hangupButton.addEventListener('click', hangup);
      poll();
  }).catch(function () { status.textContent = 'This call has expired.'; answerButton.disabled = declineButton.disabled = true; });
})();
