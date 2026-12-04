// TEMP QUESTIONS:
let questions = [
    {
        type: "mcq",
        question: "Which of the following is a non-functional requirement?",
        points: 2,
        options: [
            "The system must let students submit a quiz.",
            "Pages must respond within 2 seconds.",
            "The system must let instructors create quizzes.",
            "The system must show a list of quizzes."
        ]
    },
    {
        type: "mcq",
        question: "What does HTML stand for?",
        points: 2,
        options: [
            "Hyper Text Markup Language",
            "High Text Machine Language",
            "Hyperlinks and Text Markup Language",
            "Home Tool Markup Language"
        ]
    },
    {   
        type: "mcq",
        question: "Which language is mainly used for styling web pages?",
        points: 2,
        options: [
            "Python",
            "Java",
            "CSS",
            "C++"
        ]
        
    },
    {
    question: "HTML is a programming language.",
    type: "true_false",
    points: 1,
    options: ["True", "False"]
},
    {
        question: "Mohamed Nabil is the best TA",
        type: "true_false",
        points: 1,
        options: ["True","True"]
    }
];


let currentQuestion = 0;
let answers = [];
let timeleft = 30*60;
let timerDisplay = document.getElementById("timer");
let submitted = false;

function updateTimer(){
    let minutes = Math.floor(timeleft/60);
    let seconds = timeleft % 60;
    timerDisplay.textContent = String (minutes).padStart(2,"0") + ":" + String (seconds).padStart(2,"0");
}
updateTimer();      //<--immediately start timer

let timerInterval = setInterval(function(){
    if (timeleft>0){
        timeleft--;
    updateTimer();      //34an kol 4wya t3ml refresh lel display
}
else {
    submitQuiz(true);
}
},
1000);             //<--function runs every 1s (1000ms)

let questionTitle = document.querySelector(".question-panel h2");
let questionInfo = document.querySelector(".question-info");
let answerOptions = document.querySelector(".answers");
let questionNumbers = document.querySelectorAll(".question-number");
let answeredCount = document.getElementById("answered-count");
let remainingCount = document.getElementById("remaining-count")

function displayQuestion() {

    let question = questions[currentQuestion];

    questionTitle.textContent = question.question;

    questionInfo.innerHTML =
        "<span>Question " + (currentQuestion + 1) +
        " of " + questions.length + "</span>" +
        "<span>" + question.points + " points</span>";

    answerOptions.innerHTML = "";

    for (let i = 0; i < question.options.length; i++) {

        let label = document.createElement("label");
        label.className = "answer-option";

        let radio = document.createElement("input");
        radio.type = "radio";
        radio.name = "answer";
        radio.value = i;
        radio.disabled = submitted;

        
        if (answers[currentQuestion] == i) {
            radio.checked = true;
        }

        
        radio.addEventListener("change", function() {
            answers[currentQuestion] = i;
            updateNavigator();
        });

        label.appendChild(radio);
        label.appendChild(
            document.createTextNode(" " + question.options[i])
        );

        answerOptions.appendChild(label);
    }

    updateNavigator();
}


function nextQuestion() {
    if (currentQuestion < questions.length - 1) {
        currentQuestion++;
        displayQuestion();
    }
}


function previousQuestion() {
    if (currentQuestion > 0) {
        currentQuestion--;
        displayQuestion();
    }
}


function updateNavigator() {

    for (let i = 0; i < questionNumbers.length; i++) {

        questionNumbers[i].classList.remove("active");
        questionNumbers[i].classList.remove("answered");

        if (i === currentQuestion) {
            questionNumbers[i].classList.add("active");
        }

        if (answers[i] !== undefined) {
            questionNumbers[i].classList.add("answered");
        }
    }
    let answered = answers.filter(answer => answer !== undefined).length;
    answeredCount.textContent = answered;
    remainingCOunt.textContent = questions.length - answered;
}

function submitQuiz(auto = false){
    if (submitted){
        return;
    }
    submitted = true;
    document.querySelectorAll(".answers input, .submit-button").forEach(function(element) {
    element.disabled = true;});

    clearInterval(timerInterval);
    if (auto){
    alert("Time is up! Your quiz has been auto-submitted");
    }
    else{
        alert("Your quiz has been submitted! Good luck :)")
    }
}

document.querySelector(".next-button").addEventListener("click", nextQuestion);

document.querySelector(".previous-button").addEventListener("click", previousQuestion);

document.querySelector(".submit-button").addEventListener("click", function() {submitQuiz(false);});


questionNumbers.forEach(function(button, index) {
    button.addEventListener("click", function() {

        if (index < questions.length) {
            currentQuestion = index;
            displayQuestion();
        }

    });
});


displayQuestion();