import { Component } from '@angular/core';
import { WebcamCaptureComponent } from './components/webcam-capture/webcam-capture';

@Component({
  selector: 'app-root',
  standalone: true,
  imports: [WebcamCaptureComponent],
  template: `<app-webcam-capture></app-webcam-capture>`
})
export class App { }
