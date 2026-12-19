"""Local real-browser smoke and session isolation; never starts a tunnel."""
import argparse
import asyncio
import json
from pathlib import Path
import sys
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from playwright.async_api import async_playwright
from photolab.demo import make_ies, make_ldt


async def upload_session(browser, url, number):
    context = await browser.new_context(accept_downloads=True)
    page = await context.new_page()
    started = perf_counter()
    await page.goto(url)
    await page.get_by_role('heading', name='1. Catalogue and file selection', exact=True).wait_for(timeout=90000)
    initial = perf_counter() - started
    name = f'session-{number}.ies'
    started = perf_counter()
    await page.locator('input[type=file]').set_input_files([
        {'name': name, 'mimeType': 'application/octet-stream', 'buffer': make_ies(name, 'oval')},
        {'name': f'session-{number}.ldt', 'mimeType': 'application/octet-stream',
         'buffer': make_ldt(name, 'wide')},
    ])
    await page.get_by_role('button', name='Download ranking CSV', exact=True).wait_for(timeout=90000)
    upload = perf_counter() - started
    assert await page.get_by_role('checkbox', name='Import and save ZIP files').count() == 0
    async with page.expect_download() as download:
        await page.get_by_role('button', name='Download ranking CSV', exact=True).click()
    content = Path(await (await download.value).path()).read_text(encoding='utf-8-sig')
    assert f'session-{number}' in content
    for other in range(5):
        if other != number:
            assert f'session-{other}.' not in content
    errors = await page.locator('[data-testid="stException"]').all_text_contents()
    if errors:
        raise RuntimeError(errors)
    return context, page, {'session': number, 'initial_s': initial, 'upload_render_s': upload,
                           'ranking_csv_isolated': True, 'ies_ldt': True}


async def main(args):
    args.output.parent.mkdir(parents=True, exist_ok=True)
    stats = []
    finished = asyncio.Event()
    async def monitor():
        while not finished.is_set():
            process = await asyncio.create_subprocess_exec(
                args.docker, 'stats', '--no-stream', '--format', '{{json .}}',
                'photometrylab-app-1', stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE)
            stdout, _ = await process.communicate()
            if process.returncode == 0 and stdout.strip():
                stats.append(json.loads(stdout.decode()))
            try:
                await asyncio.wait_for(finished.wait(), timeout=1)
            except asyncio.TimeoutError:
                pass
    task = asyncio.create_task(monitor()) if args.docker else None
    async with async_playwright() as pw:
        browser = await pw.chromium.launch(channel='msedge', headless=True)
        sessions = await asyncio.gather(*(upload_session(browser, args.url, i) for i in range(args.sessions)))
        report = {'sessions': [x[2] for x in sessions], 'browser': browser.version,
                  'isolation': True, 'real_browser': True}
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        page = sessions[0][1]
        if args.features:
            started = perf_counter()
            await page.get_by_text('Load ML predictions and representatives', exact=True).click()
            await page.get_by_role('button', name='Download ML results CSV').wait_for(timeout=120000)
            report['ml_render_s'] = perf_counter() - started
            report['plotly_figures'] = await page.locator('[data-testid="stPlotlyChart"]').count()
            await page.screenshot(path=str(args.output.with_suffix('.png')), full_page=True)
        if args.catalogue:
            for method in ('LSH', 'Fourier-PCA-32 (experimental)'):
                if method != 'LSH':
                    await page.get_by_role('combobox', name='Catalogue search method', exact=True).click()
                    await page.keyboard.press('ArrowDown')
                    await page.keyboard.press('Enter')
                    await page.get_by_text('Fixed pool: 2000 candidates.', exact=False).wait_for()
                    assert await page.get_by_role('textbox', name='Fourier index directory').count() == 0
                started = perf_counter()
                await page.get_by_role('button', name='Search indexed catalogue', exact=True).click()
                if method != 'LSH':
                    # The previous LSH CSV button can remain visible during a rerun.
                    # Wait for the Fourier-specific result, not a stale download widget.
                    await page.get_by_text('Saved export:', exact=False).wait_for(timeout=180000)
                await page.get_by_role('button', name='Download indexed catalogue CSV', exact=True).wait_for(timeout=180000)
                report[method + '_search_s'] = perf_counter() - started
                args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
                async with page.expect_download() as indexed_download:
                    await page.get_by_role('button', name='Download indexed catalogue CSV', exact=True).click()
                assert Path(await (await indexed_download.value).path()).stat().st_size > 100
            started = perf_counter()
            await page.get_by_text('Browse saved luminaires', exact=True).click()
            await page.get_by_role('button', name='Add this luminaire to analysis', exact=True).wait_for(timeout=180000)
            report['catalogue_render_s'] = perf_counter() - started
            await page.get_by_text('Show associated ZIP assets', exact=True).click()
            await page.get_by_role('combobox', name='Import bundle', exact=True).wait_for(timeout=90000)
            await page.get_by_text('Original JSON metadata', exact=True).click()
            await page.locator('[data-testid="stJson"]').wait_for(timeout=90000)
            await page.locator('[data-testid="stImage"] img').first.wait_for(timeout=90000)
            report['json_and_image_preview'] = True
        finished.set()
        if task:
            await task
        report['container_stats_samples'] = stats
        args.output.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
        await browser.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--url', default='http://127.0.0.1:8501')
    parser.add_argument('--sessions', type=int, choices=(2, 5), default=2)
    parser.add_argument('--features', action='store_true')
    parser.add_argument('--catalogue', action='store_true')
    parser.add_argument('--docker', help='Docker executable, to sample container CPU/RAM during the test')
    parser.add_argument('--output', type=Path, required=True)
    asyncio.run(main(parser.parse_args()))
