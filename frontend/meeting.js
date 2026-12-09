const start = document.querySelector("#start");
const end = document.querySelector("#end");
const statusLabel = document.querySelector("#status");

function startMeeting() {
    statusLabel.textContent = "Recording";
    start.disabled = true;
    end.disabled = false;
    document.querySelector("#english").textContent = "We agreed to review the prototype on Wednesday.";
    const translation = document.querySelector("#turkish");
    translation.lang = "tr";
    translation.textContent = "Prototipi çarşamba günü incelemeye karar verdik.";
}

function endMeeting() {
    statusLabel.textContent = "Ended";
    start.disabled = false;
    end.disabled = true;
}

start.addEventListener("click", startMeeting);
end.addEventListener("click", endMeeting);
