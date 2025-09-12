@Library('DevOpsLib') _

import com.regeneron.radit.devops.*
import com.regeneron.radit.devops.Util

def ecrRepo             = 'pmpd/frappe'
def deployableBranches  = ['development', 'master' ]


def branchLabel, gitCommit, nodeImage, nginxImage, dockerEnv,
    gitBranch, canDeployImage, ecrTags, jenkinsPipeline, containerDigest


def util         = new Util()
def kubLabel = "pmpd-dataeng-buns-${UUID.randomUUID().toString()}"

def ecrCustomImageRepo = "154919775133.dkr.ecr.us-east-1.amazonaws.com/pmpd/shared"
def ecrSambal = new ecrUtil()
def ecrScraper = new ecrUtil()

pipeline {
    options {
        buildDiscarder(logRotator(numToKeepStr: '6'))
    }
    agent any
    stages {
        stage('Kube Pipeline (Build and Push to ECR)') {
            options { timeout(time: 24, unit: 'MINUTES') }
            agent {
                kubernetes {
                    yaml """
                    apiVersion: v1
                    kind: Pod
                    metadata:
                      name: ${kubLabel}
                    spec:
                      containers:
                      - name: nixbuild
                        image: ${ecrCustomImageRepo}:nix_228RB
                        imagePullPolicy: Always
                        command: ["/bin/sh"]
                        args: ["-c", "tail -f /dev/null"]
                        tty: true
                      - name: jnlp
                        image: "${util.retrieveJnlpImage()}"
                        tty: true
                    """
                }
            }
            steps {
                container("jnlp"){
                    script {
                        println "on jnlp"
                        gitCommit      = env.GIT_COMMIT.take(10) + '_' + env.BUILD_ID
                        gitBranch      = env.GIT_BRANCH - ~/.*\//
                        println """gitBranch: ${gitBranch}"""
                        canDeployImage = deployableBranches.contains(gitBranch)
                        println """canDeployImage: ${canDeployImage}"""
                        if (canDeployImage) {
                            ecrTags = [gitCommit, "buns-${gitBranch}"]
                        } else {
                            ecrTags = [gitCommit]
                        }
                    }

                }
                container("nixbuild") {
                    script {
                        println "About to build on nix"
                        sh """
                        #!/bin/env bash
                        /usr/bin/buildWithNix container
                        """
                        if (canDeployImage) {

                            sh """
                            cd /root/app
                            skopeo --insecure-policy \
                                    copy \
                                    --dest-tls-verify=false \
                                    docker-archive:./result \
                                    docker://pmpd-registry.eksprodapps.aws.regeneron.com/buns:buns${gitCommit}

                            """
                        }
                    }
                }
                // container("jnlp") {
                    script {
                        println """canDeployImage: ${canDeployImage}"""
                        if (canDeployImage) {

                            def genDockerfile =  {
                                def dockerFileContents = "FROM pmpd-registry.eksprodapps.aws.regeneron.com/buns:buns${gitCommit}"
                                sh """
                                    echo "${dockerFileContents}" > ./Dockerfile.generated
                                """
                            }
                            sleep 30 // let ecr update
                            ecrSambal.ecrBuildPublish ecrRepoName: ecrRepo, // See above Variables Example
                                    dockerfileName: "Dockerfile.generated",
                                    dockerfilePath: ".",
                                    tags: ecrTags, // See above Variables Example
                                    dockerArgs: "--no-cache", // See above Variables Example
                                    customAction: genDockerfile // See above Script Example
                        }
                    }
                // }
            }
        }

        stage('Docker Deploy'){
        when { expression { return (canDeployImage)} }
            steps {
                script {
                print "*****build job: '/UNS/Biobank-UNS/manual_k8s_deploy', parameters: [string(name: 'GIT_COMMIT_HASH', value: ${gitCommit})]*****"
                build job: 'UNS/Biobank-UNS/manual_k8s_deploy', parameters: [string(name: 'GIT_COMMIT_HASH', value: gitCommit), string(name: 'GIT_BRANCH', value: gitBranch)]
                }
            }
        }
    }

}
