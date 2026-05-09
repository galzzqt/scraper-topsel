document.addEventListener('DOMContentLoaded', () => {
    // Elements
    const btnStartLogin = document.getElementById('btn-start-login');
    const btnConfirmLogin = document.getElementById('btn-confirm-login');
    const scrapeForm = document.getElementById('scrape-form');
    const btnStartScrape = document.getElementById('btn-start-scrape');
    const btnStopProcess = document.getElementById('btn-stop-process');
    
    const logOutput = document.getElementById('log-output');
    const terminal = document.getElementById('terminal');
    
    const statusText = document.getElementById('system-status-text');
    const pulseDot = document.querySelector('.pulse-dot');
    
    let isProcessRunning = false;
    let autoScroll = true;

    // Handle terminal scrolling
    terminal.addEventListener('scroll', () => {
        // If user scrolls up, disable auto-scroll
        const isAtBottom = terminal.scrollHeight - terminal.scrollTop <= terminal.clientHeight + 50;
        autoScroll = isAtBottom;
    });

    function appendLog(text, overwrite = false) {
        if (overwrite) {
            logOutput.textContent = text;
        } else {
            logOutput.textContent += text;
        }
        
        if (autoScroll) {
            terminal.scrollTop = terminal.scrollHeight;
        }
    }

    function updateUIState(running) {
        isProcessRunning = running;
        
        if (running) {
            btnStartLogin.disabled = true;
            btnStartScrape.disabled = true;
            btnStopProcess.disabled = false;
            
            // We only enable the confirm button if we assume it's a login process,
            // but the user might be scraping. For simplicity, we just enable confirm 
            // button whenever running, but it only works if it's actually the login script.
            btnConfirmLogin.disabled = false; 
            
            statusText.textContent = "Proses Berjalan...";
            pulseDot.classList.add('active');
        } else {
            btnStartLogin.disabled = false;
            btnStartScrape.disabled = false;
            btnStopProcess.disabled = true;
            btnConfirmLogin.disabled = true;
            
            statusText.textContent = "Sistem Siaga";
            pulseDot.classList.remove('active');
        }
    }

    // Poll status every second
    async function pollStatus() {
        try {
            const res = await fetch('/api/status');
            const data = await res.json();
            
            updateUIState(data.running);
            
            if (data.logs && data.logs !== logOutput.textContent) {
                appendLog(data.logs, true);
                
                // Update status text with the latest log activity if running
                if (data.running) {
                    const lines = data.logs.trim().split('\n');
                    if (lines.length > 0) {
                        let lastLine = lines[lines.length - 1].trim();
                        // Filter out empty lines or generic symbols
                        if (lastLine.length > 2) {
                            // Strip common emojis or prefixes for a cleaner status
                            lastLine = lastLine.replace(/^[^a-zA-Z0-9]+/, '');
                            statusText.textContent = lastLine || "Proses Berjalan...";
                        }
                    }
                }
            }
            
        } catch (e) {
            console.error("Gagal mengambil status:", e);
        }
        
        setTimeout(pollStatus, 1000);
    }

    // Start polling
    pollStatus();

    // Login Management
    btnStartLogin.addEventListener('click', async () => {
        btnStartLogin.disabled = true;
        const platform = document.getElementById('platform').value;
        appendLog(`\nMembuka Browser Login untuk ${platform}...\n`);
        
        try {
            const res = await fetch('/api/login/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ platform })
            });
            const data = await res.json();
            if (!data.success) {
                alert("Galat: " + data.message);
                btnStartLogin.disabled = false;
            }
        } catch (e) {
            alert("Permintaan gagal.");
            btnStartLogin.disabled = false;
        }
    });

    btnConfirmLogin.addEventListener('click', async () => {
        btnConfirmLogin.disabled = true;
        try {
            const res = await fetch('/api/login/confirm', { method: 'POST' });
            const data = await res.json();
            if (!data.success) {
                alert("Galat: " + data.message);
                btnConfirmLogin.disabled = false;
            } else {
                appendLog("\n" + data.message + "\n");
            }
        } catch (e) {
            alert("Permintaan gagal.");
            btnConfirmLogin.disabled = false;
        }
    });

    // Scraper 
    scrapeForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        
        const platform = document.getElementById('platform').value;
        const url = document.getElementById('url').value;
        const maxReviews = document.getElementById('max_reviews').value;
        const headed = document.getElementById('headed').checked;
        
        if (!url) return;
        
        btnStartScrape.disabled = true;
        appendLog(`\nMulai Scraping ${platform} untuk: ${url}\n`);
        
        const payload = { url, headed, platform };
        if (maxReviews) {
            payload.max_reviews = parseInt(maxReviews, 10);
        }
        
        try {
            const res = await fetch('/api/scrape/start', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify(payload)
            });
            const data = await res.json();
            if (!data.success) {
                alert("Galat: " + data.message);
                btnStartScrape.disabled = false;
            }
        } catch (e) {
            alert("Permintaan gagal.");
            btnStartScrape.disabled = false;
        }
    });

    // Stop process
    btnStopProcess.addEventListener('click', async () => {
        if (!confirm("Apakah Anda yakin ingin menghentikan paksa proses ini?")) return;
        
        btnStopProcess.disabled = true;
        try {
            const res = await fetch('/api/process/stop', { method: 'POST' });
            const data = await res.json();
            if (!data.success) {
                alert("Galat: " + data.message);
            } else {
                appendLog("\n[SISTEM] Proses dihentikan paksa.\n");
            }
        } catch (e) {
            alert("Permintaan gagal.");
        }
    });
});
