"""Focused regression checks for the tester feedback; no production purchase requests."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
import json
import os

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
OUT = Path(os.environ.get('PASS_FEEDBACK_REPORT_DIR', '/tmp/pass-feedback-v5'))
OUT.mkdir(parents=True, exist_ok=True)

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Handler, directory=str(ROOT)))
Thread(target=server.serve_forever, daemon=True).start()
BASE = f'http://127.0.0.1:{server.server_port}/'
REPORT = {'checks': [], 'errors': [], 'actualAndroidDeviceTested': False}
SPY = '''(() => {
  window.__feedbackScrolls = [];
  const original = Element.prototype.scrollIntoView;
  Element.prototype.scrollIntoView = function(options) {
    if (this.matches('#questionFeedback h4')) window.__feedbackScrolls.push(options);
    return original.call(this, options);
  };
})();'''

def check(name, condition=True):
    assert condition, name
    REPORT['checks'].append(name)

def route(page, name):
    page.wait_for_function('(name) => history.state?.gyopassNavigation?.route === name', arg=name)
    assert page.locator(f'#{name}View').is_visible(), name
    assert page.url == BASE

def home(page):
    if page.locator('#homeView').is_visible():
        return
    view = page.locator('.view:not(.hidden)')
    button = view.locator('[data-route="home"]')
    if button.count():
        button.click()
    else:
        page.evaluate('history.go(-history.state.gyopassNavigation.depth)')
    route(page, 'home')
    assert page.evaluate('history.state.gyopassNavigation.depth') == 0

def back(page, name):
    page.evaluate('history.back()')
    route(page, name)

def related_line(page, type_name, selector):
    expected = page.evaluate('''type => {
      const saved = JSON.parse(localStorage.getItem('gyoseishoshi-pass:learning:v1'));
      const id = saved.resume.data.questionId;
      const item = window.GYOPASS_DATA[type].find(q => q.id === id);
      const lesson = window.GYOPASS_DATA.lessons.find(l => l.id === item.lessonId);
      const subject = window.GYOPASS_DATA.subjects.find(s => s.id === lesson.subject);
      return `関連講義：${subject.name}「${lesson.title}」`;
    }''', type_name)
    assert page.locator(selector).inner_text() == expected

def exercise(page, label):
    page.goto(BASE, wait_until='networkidle')
    route(page, 'home')
    initial_length = page.evaluate('history.length')
    check(label + ': initial home replaces at unchanged URL', page.evaluate('history.state.gyopassNavigation.depth') == 0)
    page.locator('[data-action="start-quick"]').click()
    route(page, 'quiz')
    first = page.locator('#questionText').inner_text()
    check(label + ': quick adds one entry', page.evaluate('history.length') == initial_length + 1)
    back(page, 'home')
    page.evaluate('history.forward()')
    route(page, 'quiz')
    check(label + ': browser forward restores quiz', page.locator('#questionText').inner_text() == first)
    length = page.evaluate('history.length')
    page.locator('#nextQuestion').click()
    second = page.locator('#questionText').inner_text()
    page.locator('#relatedText').click()
    route(page, 'lesson')
    lesson_length = page.evaluate('history.length')
    if page.locator('[data-action="lesson-next"]').is_enabled():
        page.locator('[data-action="lesson-next"]').click()
    check(label + ': lesson paging replaces', page.evaluate('history.length') == lesson_length)
    back(page, 'quiz')
    check(label + ': related text returns same question', page.locator('#questionText').inner_text() == second)
    page.locator('#relatedText').click()
    page.locator('[data-action="back-to-texts"]').click()
    route(page, 'quiz')
    check(label + ': in-page return restores quiz', page.locator('#questionText').inner_text() == second)
    home(page)
    page.locator('#homeView [data-route="texts"]').click()
    route(page, 'texts')
    page.locator('.subject-summary').nth(1).click()
    page.locator('.subject-card').nth(1).locator('[data-lesson]').first.click()
    route(page, 'lesson')
    back(page, 'texts')
    check(label + ': text selection restored', page.locator('.subject-summary').nth(1).get_attribute('aria-expanded') == 'true')
    page.locator('.subject-card').nth(1).locator('[data-lesson]').first.click()
    page.locator('[data-action="back-to-texts"]').click()
    route(page, 'texts')
    check(label + ': text button returns previous entry', page.evaluate('history.state.gyopassNavigation.depth') == 1)
    home(page)
    # Resuming a lesson from home has no earlier texts entry: replace the lesson.
    page.locator('#resumeCard [data-action="resume"]').click()
    route(page, 'lesson')
    length = page.evaluate('history.length')
    page.locator('[data-action="back-to-texts"]').click()
    route(page, 'texts')
    check(label + ': resumed lesson falls back without a history loop', page.evaluate('history.length') == length)
    home(page)
    page.locator('[data-action="start-quick"]').click()
    length = page.evaluate('history.length')
    for _ in range(9):
        page.locator('#nextQuestion').click()
    check(label + ': quiz paging does not add entries', page.evaluate('history.length') == length)
    page.locator('#previousQuestion').click()
    page.select_option('#quizSubject', 'administrative')
    check(label + ': subject change does not add entries', page.evaluate('history.length') == length)
    # Use a new all-subject quick session for the long five-choice feedback check.
    home(page)
    page.locator('[data-action="start-quick"]').click()
    for _ in range(10):
        if page.locator('#questionOptions button').count() == 5:
            break
        page.locator('#nextQuestion').click()
    check(label + ': quick session includes five-choice question', page.locator('#questionOptions button').count() == 5)
    check(label + ': navigation has not scrolled feedback', page.evaluate('__feedbackScrolls.length') == 0)
    page.locator('#questionOptions button').last.click()
    try:
      page.wait_for_function('''() => {
      const heading = document.querySelector('#questionFeedback h4');
      const bar = document.querySelector('#quizView .sticky-actions');
      if (!heading) return false;
      const h = heading.getBoundingClientRect(), b = bar.getBoundingClientRect();
      return h.top >= 0 && h.bottom <= Math.min(innerHeight, b.top);
      }''')
    except Exception:
      REPORT['scrollFailure'] = page.evaluate('''() => ({
        heading: document.querySelector('#questionFeedback h4')?.getBoundingClientRect().toJSON(),
        sticky: document.querySelector('#quizView .sticky-actions').getBoundingClientRect().toJSON(),
        calls: __feedbackScrolls, y:scrollY, height:innerHeight,
        route:history.state.gyopassNavigation
      })''')
      page.screenshot(path=str(OUT/'scroll-failure.png'))
      raise
    check(label + ': fresh answer scrolls heading above sticky actions', page.evaluate('__feedbackScrolls.length') == 1)
    saved = page.evaluate('JSON.parse(localStorage.getItem("gyoseishoshi-pass:learning:v1"))')
    item = page.evaluate('''saved => {
      const id = Object.values(saved.answers).sort((a,b) => a.at.localeCompare(b.at)).at(-1).questionId;
      const question = [...GYOPASS_DATA.ox, ...GYOPASS_DATA.five].find(q => q.id === id);
      const lesson = GYOPASS_DATA.lessons.find(l => l.id === question.lessonId);
      return {line:`関連講義：${GYOPASS_DATA.subjects.find(s => s.id===lesson.subject).name}「${lesson.title}」`,explanation:question.explanation,source:lesson.sources[0]?.url};
    }''', saved)
    check(label + ': quiz related lecture format', page.locator('#questionFeedback .related-lesson').inner_text() == item['line'])
    check(label + ': explanation unchanged', page.locator('#questionFeedback > p').first.inner_text() == item['explanation'])
    if item.get('source'):
        check(label + ': e-Gov link unchanged', page.locator('#questionFeedback > a').first.get_attribute('href') == item['source'])
    home(page)
    page.reload(wait_until='networkidle')
    route(page, 'home')
    page.locator('#resumeCard [data-action="resume"]').click()
    route(page, 'quiz')
    check(label + ': resume does not auto-scroll feedback', page.evaluate('__feedbackScrolls.length') == 0)
    if '結果' in page.locator('#nextQuestion').inner_text():
        page.locator('#previousQuestion').click()
        page.locator('#nextQuestion').click()
    else:
        page.locator('#nextQuestion').click()
        page.locator('#previousQuestion').click()
    check(label + ': answered problem redisplay does not auto-scroll', page.evaluate('__feedbackScrolls.length') == 0)
    # No app history fallback for both back-to-quiz and home controls.
    page.locator('#relatedText').click()
    page.evaluate("history.replaceState(null, '')")
    page.locator('[data-action="back-to-texts"]').click()
    route(page, 'quiz')
    check(label + ': missing-history return fallback', page.evaluate('history.state.gyopassNavigation.depth') == 1)
    page.evaluate("history.replaceState(null, '')")
    home(page)
    page.locator('[data-action="start-multi"]').click()
    route(page, 'multi')
    length = page.evaluate('history.length')
    page.locator('[data-action="multi-next"]').click()
    page.locator('[data-action="multi-prev"]').click()
    check(label + ': multi paging replaces', page.evaluate('history.length') == length)
    for i in range(2): page.locator('[data-multi-word]').nth(i).click()
    back(page, 'home')
    page.evaluate('history.forward()')
    route(page, 'multi')
    check(label + ': multi selection restored', page.locator('[data-multi-word].active').count() == 2)
    for i in range(2,4): page.locator('[data-multi-word]').nth(i).click()
    page.locator('[data-action="multi-check"]').click()
    related_line(page, 'multi', '#multiContent .related-lesson')
    check(label + ': multi related lecture format')
    home(page)
    page.locator('[data-action="start-written"]').click()
    route(page, 'written')
    length = page.evaluate('history.length')
    page.locator('[data-action="written-next"]').click()
    page.locator('[data-action="written-prev"]').click()
    check(label + ': written paging replaces', page.evaluate('history.length') == length)
    page.locator('#writtenAnswer').fill('要件と結論を確認する答案')
    back(page, 'home')
    page.evaluate('history.forward()')
    route(page, 'written')
    check(label + ': written draft restored', page.locator('#writtenAnswer').input_value() == '要件と結論を確認する答案')
    page.locator('[data-action="written-reveal"]').click()
    related_line(page, 'written', '#writtenContent .related-lesson')
    check(label + ': written related lecture format')
    home(page)
    page.locator('[data-route="stats"]').first.click()
    route(page, 'stats')
    back(page, 'home')
    page.locator('[data-action="start-quick"]').click()
    for _ in range(10): page.locator('#nextQuestion').click()
    route(page, 'stats')
    back(page, 'quiz')
    check(label + ': stats returns to preceding quiz', page.locator('#quizCounter').inner_text() == '10 / 10')
    home(page)
    page.locator('[data-action="start-written"]').click()
    route(page, 'written')
    back(page, 'home')
    page.locator('[data-route="stats"]').first.click()
    route(page, 'stats')
    page.evaluate('history.forward()')
    check(label + ': new branch after back remains valid', page.evaluate('history.state.gyopassNavigation.route') == 'stats')
    home(page)
    check(label + ': restore purchase entry retained', page.locator('footer [data-action="restore-purchases"]').is_visible())
    check(label + ': related app link retained', page.locator('.pass-related-nav a').count() == 1)
    page.locator('#membershipCard [data-action="open-premium"]').click()
    check(label + ': purchase dialog retained', page.locator('#premiumDialog').is_visible())
    page.locator('#premiumDialog .dialog-close').click()
    check(label + ': learning schema unchanged', page.evaluate('JSON.parse(localStorage.getItem("gyoseishoshi-pass:learning:v1")).schema') == 1)

try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path='/usr/bin/chromium', headless=True, args=['--no-sandbox'])
        for width, height in [(390,844),(1280,900)]:
            context = browser.new_context(viewport={'width':width,'height':height}, service_workers='block')
            context.add_init_script(SPY)
            page = context.new_page()
            page.on('pageerror', lambda error: REPORT['errors'].append(str(error)))
            page.on('console', lambda message: REPORT['errors'].append(message.text) if message.type == 'error' else None)
            exercise(page, str(width))
            context.close()
        context = browser.new_context(viewport={'width':390,'height':844}, reduced_motion='reduce', service_workers='block')
        context.add_init_script(SPY)
        page=context.new_page();page.goto(BASE,wait_until='networkidle')
        page.locator('[data-action="start-quick"]').click()
        page.locator('#questionOptions button').last.click()
        page.wait_for_function('__feedbackScrolls.length === 1')
        check('reduced motion uses immediate feedback scroll', page.evaluate('__feedbackScrolls[0].behavior') == 'instant')
        context.close();browser.close()
    check('no console errors', not REPORT['errors'])
    REPORT['passed'] = True
finally:
    server.shutdown()
    (OUT/'browser-verification.json').write_text(json.dumps(REPORT,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'passed':REPORT['passed'],'checks':len(REPORT['checks']),'errors':REPORT['errors'],'report':str(OUT/'browser-verification.json')},ensure_ascii=False))
