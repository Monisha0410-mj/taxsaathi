// The scrolling announcement bar on the Ask TaxSaathi landing page (nowhere else).
//
// Only add a government item after reading it on an official site, and keep its link and the date you
// checked it. Do not add deadlines: they go out of date while the bar keeps scrolling.
(() => {
  const ITEMS = [
    { href: '#tutorials', text: [
      'New: tutorials with voice narration in six languages.',
      'ಹೊಸದು: ಆರು ಭಾಷೆಗಳಲ್ಲಿ ಧ್ವನಿ ಇರುವ ಪಾಠಗಳು.',
      'नया: छह भाषाओं में आवाज़ वाले ट्यूटोरियल।',
      'కొత్తది: ఆరు భాషలలో వాయిస్ ఉన్న పాఠాలు.',
      'புதியது: ஆறு மொழிகளில் குரலுடன் பாடங்கள்.',
      'പുതിയത്: ആറ് ഭാഷകളിൽ ശബ്ദമുള്ള പാഠങ്ങൾ.'] },
    { href: '#profile', text: [
      'New: a Profile & Settings page. Select your name in the menu.',
      'ಹೊಸದು: ಪ್ರೊಫೈಲ್ ಮತ್ತು ಸೆಟ್ಟಿಂಗ್ ಪುಟ. ಮೆನುವಿನಲ್ಲಿ ನಿಮ್ಮ ಹೆಸರನ್ನು ಒತ್ತಿ.',
      'नया: प्रोफ़ाइल और सेटिंग्स पेज। मेनू में अपना नाम दबाएँ।',
      'కొత్తది: ప్రొఫైల్ & సెట్టింగ్‌ల పేజీ. మెనూలో మీ పేరు నొక్కండి.',
      'புதியது: சுயவிவரம் & அமைப்புகள் பக்கம். பட்டியலில் உங்கள் பெயரை அழுத்துங்கள்.',
      'പുതിയത്: പ്രൊഫൈൽ & ക്രമീകരണ പേജ്. മെനുവിൽ നിങ്ങളുടെ പേര് അമർത്തുക.'] },
    // Checked 14 Dec 2026: Press Information Bureau release, and the e-filing portal home page.
    { href: 'https://www.pib.gov.in/PressReleasePage.aspx?PRID=2248005', text: [
      'The Income-tax Act, 2025 has been in force since 1 April 2026.',
      'ಆದಾಯ ತೆರಿಗೆ ಕಾಯ್ದೆ, 2025 ಏಪ್ರಿಲ್ 1, 2026 ರಿಂದ ಜಾರಿಯಲ್ಲಿದೆ.',
      'आयकर अधिनियम, 2025 1 अप्रैल 2026 से लागू है।',
      'ఆదాయపు పన్ను చట్టం, 2025 2026 ఏప్రిల్ 1 నుండి అమలులో ఉంది.',
      'வருமான வரிச் சட்டம், 2025 2026 ஏப்ரல் 1 முதல் நடைமுறையில் உள்ளது.',
      'ആദായനികുതി നിയമം, 2025 2026 ഏപ്രിൽ 1 മുതൽ പ്രാബല്യത്തിലുണ്ട്.'] },
    // Checked 14 Dec 2026: CBDT press release of 5 February 2016 on incometax.gov.in.
    { href: 'https://www.incometax.gov.in/iec/foportal/sites/default/files/2020-08/Press-Release-Anti-Phishing-email-05-02-2016.pdf', text: [
      'Stay safe: the Income Tax Department never asks for your PIN or password by email.',
      'ಎಚ್ಚರ: ಆದಾಯ ತೆರಿಗೆ ಇಲಾಖೆ ಇಮೇಲ್ ಮೂಲಕ ನಿಮ್ಮ PIN ಅಥವಾ ಪಾಸ್‌ವರ್ಡ್ ಎಂದೂ ಕೇಳುವುದಿಲ್ಲ.',
      'सावधान: आयकर विभाग ईमेल से कभी आपका PIN या पासवर्ड नहीं माँगता।',
      'జాగ్రత్త: ఆదాయపు పన్ను శాఖ ఇమెయిల్ ద్వారా మీ PIN లేదా పాస్‌వర్డ్ ఎప్పుడూ అడగదు.',
      'கவனம்: வருமான வரித்துறை மின்னஞ்சலில் உங்கள் PIN அல்லது கடவுச்சொல்லை ஒருபோதும் கேட்காது.',
      'ശ്രദ്ധിക്കുക: ആദായനികുതി വകുപ്പ് ഇമെയിൽ വഴി നിങ്ങളുടെ PIN-ഓ പാസ്‌വേഡോ ഒരിക്കലും ചോദിക്കില്ല.'] },
    { href: 'https://www.incometax.gov.in/iec/foportal/', text: [
      'TaxSaathi answers from the 2021–22 to 2025–26 Budget speeches. For newer rules, check incometax.gov.in.',
      'TaxSaathi 2021–22 ರಿಂದ 2025–26 ರ ಬಜೆಟ್ ಭಾಷಣಗಳಿಂದ ಉತ್ತರಿಸುತ್ತದೆ. ಹೊಸ ನಿಯಮಗಳಿಗೆ incometax.gov.in ನೋಡಿ.',
      'TaxSaathi 2021–22 से 2025–26 के बजट भाषणों से जवाब देता है। नए नियमों के लिए incometax.gov.in देखें।',
      'TaxSaathi 2021–22 నుండి 2025–26 బడ్జెట్ ప్రసంగాల నుండి సమాధానమిస్తుంది. కొత్త నియమాలకు incometax.gov.in చూడండి.',
      'TaxSaathi 2021–22 முதல் 2025–26 வரையான பட்ஜெட் உரைகளிலிருந்து பதிலளிக்கிறது. புதிய விதிகளுக்கு incometax.gov.in பாருங்கள்.',
      'TaxSaathi 2021–22 മുതൽ 2025–26 വരെയുള്ള ബജറ്റ് പ്രസംഗങ്ങളിൽ നിന്നാണ് ഉത്തരം നൽകുന്നത്. പുതിയ നിയമങ്ങൾക്ക് incometax.gov.in കാണുക.'] },
  ];
  const LABEL = ['Update', 'ಹೊಸ ಮಾಹಿತಿ', 'अपडेट', 'అప్‌డేట్', 'புதுப்பிப்பு', 'അപ്‌ഡേറ്റ്'];
  const PIXELS_PER_SECOND = 55;

  const bar = $('#ticker');
  const track = $('#ticker-track');
  const toggle = $('#ticker-toggle');

  // Two identical copies side by side: sliding by exactly one copy loops without a jump.
  function render() {
    const i = Math.max(0, window.TUTORIAL_LANGUAGES.indexOf(currentLanguage()));
    const group = (copy) => `<ul class="ticker-group"${copy ? ' aria-hidden="true"' : ''}>${ITEMS.map((item) => {
      const outside = item.href.startsWith('https:');
      return `<li><a href="${item.href}"${outside ? ' target="_blank" rel="noopener"' : ''}${copy ? ' tabindex="-1"' : ''}>${esc(item.text[i])}${outside ? icon('open_in_new') : ''}</a></li>`;
    }).join('')}</ul>`;
    $('#ticker-label').textContent = LABEL[i];
    track.innerHTML = group(false) + group(true);
    pace();
  }

  // The same speed in every language and on every screen.
  function pace() {
    const width = track.firstElementChild?.getBoundingClientRect().width;
    if (width) track.style.animationDuration = `${Math.round(width / PIXELS_PER_SECOND)}s`;
  }

  function paused(on) {
    bar.classList.toggle('paused', on);
    toggle.setAttribute('aria-label', t(on ? 'Play' : 'Pause'));
    toggle.innerHTML = icon(on ? 'play_arrow' : 'pause');
  }

  toggle.addEventListener('click', () => paused(!bar.classList.contains('paused')));
  window.addEventListener('languagechange-taxsaathi', () => { render(); paused(bar.classList.contains('paused')); });
  if (window.ResizeObserver) new ResizeObserver(pace).observe(bar); // also fires when the page is shown again
  render();
  paused(false);
})();
